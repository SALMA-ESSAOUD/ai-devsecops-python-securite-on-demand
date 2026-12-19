"""Création du paiement et webhook Hyperswitch (TP2, parties 2, 3 et 5).

Aucun appel réseau : le client Hyperswitch est simulé.
"""

import hashlib
import hmac
import json
import secrets
from unittest.mock import patch

import pytest
from django.conf import settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User
from apps.audit.models import ActionType, AuditLog
from apps.catalogue.models import Offre
from apps.missions.models import Commande, EtatCommande
from apps.payments.hyperswitch_client import HyperswitchError, ObjetInconnu
from apps.payments.models import ProcessedPaymentEvent, Recu

pytestmark = pytest.mark.django_db

URL_CREATE = "/api/payments/create-payment-intent/"
URL_WEBHOOK = "/api/payments/webhook/"
CREER = "apps.payments.views.hyperswitch_client.creer_paiement"
LIRE = "apps.payments.services.hyperswitch_client.lire_paiement"


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def cle_webhook(settings):
    settings.HYPERSWITCH_WEBHOOK_KEY = "cle-webhook-" + secrets.token_hex(24)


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


def _evenement(commande_id, event_type="payment_succeeded", payment_id="pay_test"):
    return json.dumps(
        {
            "merchant_id": "merchant_test",
            "event_id": f"evt_{secrets.token_hex(8)}",
            "event_type": event_type,
            "content": {
                "type": "payment_details",
                "object": {
                    "payment_id": payment_id,
                    "status": "succeeded",
                    "metadata": {"commande_id": str(commande_id)},
                },
            },
            "timestamp": "2026-12-19T10:00:00Z",
        }
    ).encode()


def _signer(payload: bytes, cle: str | None = None) -> str:
    cle = cle or settings.HYPERSWITCH_WEBHOOK_KEY
    return hmac.new(cle.encode(), payload, hashlib.sha512).hexdigest()


def _webhook(payload: bytes, signature: str | None = None):
    entetes = {}
    if signature is not None:
        entetes["HTTP_X_WEBHOOK_SIGNATURE_512"] = signature
    return APIClient().post(
        URL_WEBHOOK, data=payload, content_type="application/json", **entetes
    )


def _paiement_api(commande, **surcharges):
    paiement = {
        "payment_id": "pay_test",
        "status": "succeeded",
        "amount": commande.montant_centimes,
        "currency": commande.devise.upper(),
        "metadata": {"commande_id": str(commande.id)},
    }
    paiement.update(surcharges)
    return paiement


# ── Création du paiement ─────────────────────────────────────────────────────


@patch(CREER)
def test_creation_paiement(mock_creer, api_client, commande):
    mock_creer.return_value = {
        "payment_id": "pay_123",
        "client_secret": "pay_123_secret_abc",
        "status": "requires_payment_method",
    }

    response = api_client.post(
        URL_CREATE, {"commande_id": str(commande.id)}, format="json"
    )

    assert response.status_code == 201
    assert response.data == {
        "client_secret": "pay_123_secret_abc",
        "payment_id": "pay_123",
    }
    # Montant et devise viennent de la commande, jamais du client.
    mock_creer.assert_called_once_with(
        montant_centimes=commande.montant_centimes,
        devise=commande.devise,
        commande_id=str(commande.id),
    )
    assert AuditLog.objects.filter(action=ActionType.PAIEMENT_INITIE).count() == 1


@patch(CREER)
def test_montant_envoye_par_le_client_ignore(mock_creer, api_client, commande):
    mock_creer.return_value = {"payment_id": "pay_1", "client_secret": "s"}
    api_client.post(
        URL_CREATE,
        {"commande_id": str(commande.id), "amount": 1, "montant_centimes": 1},
        format="json",
    )
    assert mock_creer.call_args.kwargs["montant_centimes"] == commande.montant_centimes


@patch(CREER, side_effect=HyperswitchError("injoignable"))
def test_creation_paiement_service_indisponible(_mock, api_client, commande):
    response = api_client.post(
        URL_CREATE, {"commande_id": str(commande.id)}, format="json"
    )
    assert response.status_code == 503
    # Message neutre : aucun détail interne de l'erreur.
    assert "injoignable" not in str(response.data)


def test_creation_paiement_commande_d_un_autre_client(commande, autre_user):
    """BOLA : la commande d'un autre client répond 404, sans appel à Hyperswitch."""
    other = APIClient()
    other.credentials(
        HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(autre_user).access_token}"
    )
    with patch(CREER) as mock_creer:
        response = other.post(
            URL_CREATE, {"commande_id": str(commande.id)}, format="json"
        )
    assert response.status_code == 404
    # Message générique : le nom du modèle n'apparaît pas (campagne Burp, Vuln-05).
    assert response.data == {"detail": "Non trouvé."}
    mock_creer.assert_not_called()


def test_creation_paiement_commande_deja_payee(api_client, commande):
    commande.marquer_payee()
    with patch(CREER) as mock_creer:
        response = api_client.post(
            URL_CREATE, {"commande_id": str(commande.id)}, format="json"
        )
    assert response.status_code == 400
    mock_creer.assert_not_called()


def test_creation_paiement_non_authentifie(commande):
    response = APIClient().post(
        URL_CREATE, {"commande_id": str(commande.id)}, format="json"
    )
    assert response.status_code == 401


# ── Webhook ──────────────────────────────────────────────────────────────────


def test_webhook_paiement_reussi(commande):
    payload = _evenement(commande.id)
    with patch(LIRE, return_value=_paiement_api(commande)) as mock_lire:
        response = _webhook(payload, _signer(payload))

    assert response.status_code == 200
    assert response.data == {"status": "ok"}
    mock_lire.assert_called_once_with("pay_test")
    commande.refresh_from_db()
    assert commande.etat == EtatCommande.PAYEE
    recu = Recu.objects.get(commande=commande)
    assert recu.reference_paiement == "pay_test"
    assert recu.montant_centimes == commande.montant_centimes


def test_webhook_sans_signature_refuse(commande):
    payload = _evenement(commande.id)
    with patch(LIRE) as mock_lire:
        response = _webhook(payload)
    assert response.status_code == 400
    mock_lire.assert_not_called()
    commande.refresh_from_db()
    assert commande.etat == EtatCommande.EN_ATTENTE_PAIEMENT


def test_faux_webhook_mauvaise_cle_refuse(commande):
    """TP2 Q30 : faux webhook signé avec une autre clé."""
    payload = _evenement(commande.id)
    with patch(LIRE) as mock_lire:
        response = _webhook(payload, _signer(payload, "z" * 48))
    assert response.status_code == 400
    mock_lire.assert_not_called()
    commande.refresh_from_db()
    assert commande.etat == EtatCommande.EN_ATTENTE_PAIEMENT


@pytest.mark.parametrize(
    "surcharges",
    [
        {"status": "requires_payment_method"},
        {"status": "failed"},
        {"amount": 1},
        {"currency": "USD"},
        {"metadata": {}},
        {"metadata": {"commande_id": "pas-un-uuid"}},
    ],
)
def test_webhook_signe_mais_non_confirme_par_api(commande, surcharges):
    """TP2 Q31 : même avec la vraie clé, un faux avis de paiement ne suffit pas.

    L'API Hyperswitch fait foi : statut, montant, devise et commande_id
    doivent correspondre."""
    payload = _evenement(commande.id)
    with patch(LIRE, return_value=_paiement_api(commande, **surcharges)):
        response = _webhook(payload, _signer(payload))

    assert response.status_code == 200
    assert response.data == {"status": "ignored"}
    commande.refresh_from_db()
    assert commande.etat == EtatCommande.EN_ATTENTE_PAIEMENT
    assert not Recu.objects.filter(commande=commande).exists()
    assert AuditLog.objects.filter(action=ActionType.PAIEMENT_ECHEC).exists()


def test_webhook_api_injoignable_renvoie_503_et_pourra_etre_rejoue(commande):
    payload = _evenement(commande.id)
    with patch(LIRE, side_effect=HyperswitchError("panne")):
        response = _webhook(payload, _signer(payload))
    assert response.status_code == 503
    # L'événement n'est pas marqué traité : le renvoi de Hyperswitch passera.
    assert ProcessedPaymentEvent.objects.count() == 0

    with patch(LIRE, return_value=_paiement_api(commande)):
        response = _webhook(payload, _signer(payload))
    assert response.data == {"status": "ok"}
    commande.refresh_from_db()
    assert commande.etat == EtatCommande.PAYEE


def test_webhook_rejeu(commande):
    """Le même event_id rejoué ne produit qu'un reçu."""
    payload = _evenement(commande.id)
    with patch(LIRE, return_value=_paiement_api(commande)):
        assert _webhook(payload, _signer(payload)).data == {"status": "ok"}
        rejeu = _webhook(payload, _signer(payload))
    assert rejeu.status_code == 200
    assert rejeu.data == {"status": "already_processed"}
    assert Recu.objects.filter(commande=commande).count() == 1


@pytest.mark.parametrize(
    "payload",
    [b"pas du json", b"[]", b'{"event_type": "payment_succeeded"}'],
)
def test_webhook_payload_mal_forme(payload):
    assert _webhook(payload, _signer(payload)).status_code == 400


def test_webhook_paiement_echoue_ne_paie_pas(commande):
    payload = _evenement(commande.id, event_type="payment_failed")
    with patch(LIRE) as mock_lire:
        response = _webhook(payload, _signer(payload))
    assert response.data == {"status": "ok"}
    mock_lire.assert_not_called()
    commande.refresh_from_db()
    assert commande.etat == EtatCommande.EN_ATTENTE_PAIEMENT


@pytest.mark.parametrize(
    "erreur",
    [ObjetInconnu("404"), None],
    ids=["paiement-inconnu", "identifiant-invalide"],
)
def test_webhook_paiement_inconnu_ignore(commande, erreur):
    """Campagne paiement, O-1 : un faux avis citant un paiement inconnu de
    Hyperswitch (ou un identifiant hors liste blanche) est ignoré, pas 503."""
    if erreur is None:
        payload = _evenement(commande.id, payment_id="../refunds")
        response = _webhook(payload, _signer(payload))
    else:
        payload = _evenement(commande.id, payment_id="pay_inexistant")
        with patch(LIRE, side_effect=erreur):
            response = _webhook(payload, _signer(payload))
    assert response.status_code == 200
    assert response.data == {"status": "ignored"}
    commande.refresh_from_db()
    assert commande.etat == EtatCommande.EN_ATTENTE_PAIEMENT
    assert not Recu.objects.filter(commande=commande).exists()


def test_recu_d_un_autre_client_message_generique(commande, autre_user):
    commande.marquer_payee()
    recu = Recu.objects.create(
        commande=commande,
        user=commande.client,
        montant_centimes=commande.montant_centimes,
        devise=commande.devise,
        reference_paiement="pay_test",
    )
    other = APIClient()
    other.credentials(
        HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(autre_user).access_token}"
    )
    response = other.get(f"/api/payments/recus/{recu.id}/")
    assert response.status_code == 404
    assert response.data == {"detail": "Non trouvé."}
