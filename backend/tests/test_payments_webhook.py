"""Tests de l'API PaymentIntent et du webhook Stripe (tâche 2.4)."""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
import stripe
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User
from apps.catalogue.models import Offre
from apps.missions.models import Commande, EtatCommande
from apps.payments.models import ProcessedStripeEvent

pytestmark = pytest.mark.django_db

URL_CREATE = "/api/payments/create-payment-intent/"
URL_WEBHOOK = "/api/payments/webhook/"


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def offre():
    return Offre.objects.get(slug="test-intrusion")


@pytest.fixture
def client_user():
    return User.objects.create_user(email="client@test.com", password="Pass1234!")


@pytest.fixture
def autre_user():
    return User.objects.create_user(email="autre@test.com", password="Pass1234!")


@pytest.fixture
def commande(client_user, offre):
    return Commande.objects.creer(
        client=client_user,
        offre=offre,
        perimetre_type="domaine",
        perimetre_valeur="exemple-fictif.com",
    )


@pytest.fixture
def api_client(client_user):
    client = APIClient()
    token = RefreshToken.for_user(client_user).access_token
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


# ── Tests CreatePaymentIntentView ─────────────────────────────────────────────


@patch("apps.payments.views.stripe.PaymentIntent.create")
def test_create_payment_intent_success(mock_create, api_client, commande):
    mock_pi = MagicMock()
    mock_pi.client_secret = "pi_test_secret"
    mock_pi.id = "pi_test_id"
    mock_create.return_value = mock_pi

    response = api_client.post(
        URL_CREATE,
        {"commande_id": str(commande.id)},
        format="json",
    )

    assert response.status_code == 201
    assert "client_secret" in response.data
    assert "payment_intent_id" in response.data
    assert response.data["client_secret"] == "pi_test_secret"
    assert response.data["payment_intent_id"] == "pi_test_id"
    mock_create.assert_called_once_with(
        amount=commande.montant_centimes,
        currency=commande.devise.lower(),
        metadata={"commande_id": str(commande.id)},
    )


def test_create_payment_intent_commande_not_found(api_client, commande, autre_user):
    """La commande appartient à un autre utilisateur → 404 (BOLA)."""
    other_client = APIClient()
    token = RefreshToken.for_user(autre_user).access_token
    other_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    response = other_client.post(
        URL_CREATE,
        {"commande_id": str(commande.id)},
        format="json",
    )

    assert response.status_code == 404


def test_create_payment_intent_already_paid(api_client, commande):
    """Commande déjà payée → 400."""
    commande.marquer_payee()

    with patch("apps.payments.views.stripe.PaymentIntent.create") as mock_create:
        response = api_client.post(
            URL_CREATE,
            {"commande_id": str(commande.id)},
            format="json",
        )

    assert response.status_code == 400
    mock_create.assert_not_called()


def test_create_payment_intent_unauthenticated(commande):
    """Requête sans token → 401."""
    client = APIClient()
    response = client.post(
        URL_CREATE,
        {"commande_id": str(commande.id)},
        format="json",
    )
    assert response.status_code == 401


# ── Tests StripeWebhookView ───────────────────────────────────────────────────


@patch("apps.payments.views.mark_commande_paid")
@patch("apps.payments.views.stripe.Webhook.construct_event")
def test_webhook_payment_succeeded(mock_construct, mock_mark, commande):
    mock_construct.return_value = SimpleNamespace(
        id="evt_test_succeeded",
        type="payment_intent.succeeded",
        data=SimpleNamespace(
            object=SimpleNamespace(
                id="pi_test",
                metadata={"commande_id": str(commande.id)},
            )
        ),
    )

    client = APIClient()
    response = client.post(
        URL_WEBHOOK,
        data=b'{"type":"payment_intent.succeeded"}',
        content_type="application/json",
        HTTP_STRIPE_SIGNATURE="t=1,v1=sig",
    )

    assert response.status_code == 200
    assert response.data["status"] == "ok"
    mock_mark.assert_called_once_with(
        str(commande.id),
        payment_intent_id="pi_test",
        montant_recu=None,
        devise_recue=None,
    )


@patch("apps.payments.views.stripe.Webhook.construct_event")
def test_webhook_invalid_signature(mock_construct):
    mock_construct.side_effect = stripe.error.SignatureVerificationError(
        "Invalid signature", "sig_header"
    )

    client = APIClient()
    response = client.post(
        URL_WEBHOOK,
        data=b'{"type":"payment_intent.succeeded"}',
        content_type="application/json",
        HTTP_STRIPE_SIGNATURE="t=bad,v1=bad",
    )

    assert response.status_code == 400


@patch("apps.payments.views.mark_commande_paid")
@patch("apps.payments.views.stripe.Webhook.construct_event")
def test_webhook_replay_attack(mock_construct, mock_mark, commande):
    """Un event déjà enregistré ne déclenche pas mark_commande_paid."""
    ProcessedStripeEvent.objects.create(
        event_id="evt_replay_001",
        event_type="payment_intent.succeeded",
    )

    mock_construct.return_value = SimpleNamespace(
        id="evt_replay_001",
        type="payment_intent.succeeded",
        data=SimpleNamespace(
            object=SimpleNamespace(
                id="pi_test",
                metadata={"commande_id": str(commande.id)},
            )
        ),
    )

    client = APIClient()
    response = client.post(
        URL_WEBHOOK,
        data=b'{"type":"payment_intent.succeeded"}',
        content_type="application/json",
        HTTP_STRIPE_SIGNATURE="t=1,v1=sig",
    )

    assert response.status_code == 200
    assert response.data["status"] == "already_processed"
    mock_mark.assert_not_called()


# ── Revue de sécurité P2 : pas de fuite d'erreur, montant vérifié ─────────────


@patch("apps.payments.views.stripe.PaymentIntent.create")
def test_create_payment_intent_erreur_stripe_generique(
    mock_create, api_client, commande
):
    """Le détail de l'erreur Stripe n'est jamais renvoyé au client."""
    mock_create.side_effect = stripe.error.StripeError(
        "Invalid API Key provided: sk_test_****abcd"
    )
    response = api_client.post(
        URL_CREATE, {"commande_id": str(commande.id)}, format="json"
    )
    assert response.status_code == 503
    assert "sk_test" not in str(response.data)
    assert "Invalid API Key" not in str(response.data)


@patch("apps.payments.views.mark_commande_paid")
@patch("apps.payments.views.stripe.Webhook.construct_event")
def test_webhook_transmet_montant_et_devise(mock_construct, mock_mark, commande):
    mock_construct.return_value = SimpleNamespace(
        id="evt_montant",
        type="payment_intent.succeeded",
        data=SimpleNamespace(
            object=SimpleNamespace(
                id="pi_montant",
                amount_received=commande.montant_centimes,
                currency="eur",
                metadata={"commande_id": str(commande.id)},
            )
        ),
    )
    response = APIClient().post(
        URL_WEBHOOK,
        data=b"{}",
        content_type="application/json",
        HTTP_STRIPE_SIGNATURE="t=1,v1=sig",
    )
    assert response.status_code == 200
    mock_mark.assert_called_once_with(
        str(commande.id),
        payment_intent_id="pi_montant",
        montant_recu=commande.montant_centimes,
        devise_recue="eur",
    )


def test_montant_incoherent_ne_marque_pas_payee(commande):
    from apps.payments.models import Recu
    from apps.payments.services import mark_commande_paid

    mark_commande_paid(
        str(commande.id),
        payment_intent_id="pi_x",
        montant_recu=commande.montant_centimes - 1,
        devise_recue=commande.devise,
    )
    commande.refresh_from_db()
    assert commande.etat == EtatCommande.EN_ATTENTE_PAIEMENT
    assert not Recu.objects.filter(commande=commande).exists()


def test_devise_incoherente_ne_marque_pas_payee(commande):
    from apps.payments.services import mark_commande_paid

    autre = "usd" if commande.devise.lower() != "usd" else "eur"
    mark_commande_paid(
        str(commande.id),
        payment_intent_id="pi_x",
        montant_recu=commande.montant_centimes,
        devise_recue=autre,
    )
    commande.refresh_from_db()
    assert commande.etat == EtatCommande.EN_ATTENTE_PAIEMENT


def test_montant_et_devise_coherents_marquent_payee(commande):
    from apps.payments.services import mark_commande_paid

    mark_commande_paid(
        str(commande.id),
        payment_intent_id="pi_x",
        montant_recu=commande.montant_centimes,
        devise_recue=commande.devise.upper(),
    )
    commande.refresh_from_db()
    assert commande.etat == EtatCommande.PAYEE
