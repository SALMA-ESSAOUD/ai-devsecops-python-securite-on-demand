"""Anti-fraude du paiement côté application (T23).

Limite de créations de paiement par client et blocage après des paiements
refusés à répétition. Aucun appel réseau : Hyperswitch est simulé.
"""

import hashlib
import hmac
import json
import secrets
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User
from apps.audit.models import ActionType, AuditLog, Result
from apps.catalogue.models import Offre
from apps.missions.models import Commande
from apps.payments import antifraude
from apps.payments.views import MESSAGE_ANTIFRAUDE

pytestmark = pytest.mark.django_db

URL_CREATE = "/api/payments/create-payment-intent/"
URL_WEBHOOK = "/api/payments/webhook/"
CREER = "apps.payments.views.hyperswitch_client.creer_paiement"


@pytest.fixture(autouse=True)
def cle_webhook(settings):
    settings.HYPERSWITCH_WEBHOOK_KEY = "cle-webhook-" + secrets.token_hex(24)


@pytest.fixture
def client_user():
    return User.objects.create_user(email="client@test.com", password="Pass1234!")


@pytest.fixture
def autre_user():
    return User.objects.create_user(email="autre@test.com", password="Pass1234!")


def _commande(user):
    return Commande.objects.creer(
        client=user,
        offre=Offre.objects.get(slug="test-intrusion"),
        perimetre_type="domaine",
        perimetre_valeur="exemple-fictif.com",
    )


def _api(user):
    api = APIClient()
    api.credentials(
        HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}"
    )
    return api


def _payer(api, commande):
    return api.post(URL_CREATE, {"commande_id": str(commande.id)}, format="json")


def _journaliser(user, action, n, result=Result.SUCCES, il_y_a=None):
    for _ in range(n):
        AuditLog.objects.create(actor=user, action=action, result=result)
    if il_y_a is not None:
        AuditLog.objects.filter(actor=user, action=action).update(
            created_at=timezone.now() - il_y_a
        )


def _webhook_echec(commande):
    payload = json.dumps(
        {
            "event_id": f"evt_{secrets.token_hex(8)}",
            "event_type": "payment_failed",
            "content": {
                "type": "payment_details",
                "object": {
                    "payment_id": f"pay_{secrets.token_hex(4)}",
                    "status": "failed",
                    "metadata": {"commande_id": str(commande.id)},
                },
            },
        }
    ).encode()
    signature = hmac.new(
        settings.HYPERSWITCH_WEBHOOK_KEY.encode(), payload, hashlib.sha512
    ).hexdigest()
    return APIClient().post(
        URL_WEBHOOK,
        data=payload,
        content_type="application/json",
        HTTP_X_WEBHOOK_SIGNATURE_512=signature,
    )


# ── Limite de tentatives ──────────────────────────────────────────────────────


@patch(CREER, return_value={"payment_id": "pay_1", "client_secret": "s"})
def test_limite_de_tentatives_par_heure(mock_creer, client_user, autre_user):
    api = _api(client_user)
    commande = _commande(client_user)
    for _ in range(antifraude.TENTATIVES_MAX):
        assert _payer(api, commande).status_code == 201

    rep = _payer(api, commande)

    assert rep.status_code == 429
    assert rep.data == {"detail": MESSAGE_ANTIFRAUDE}
    assert rep["Retry-After"] == "3600"
    assert mock_creer.call_count == antifraude.TENTATIVES_MAX
    refus = AuditLog.objects.get(
        actor=client_user, action=ActionType.PAIEMENT_INITIE, result=Result.ECHEC
    )
    assert refus.detail == "anti-fraude : trop_de_tentatives"
    # Un autre client n'est pas touché.
    assert _payer(_api(autre_user), _commande(autre_user)).status_code == 201


@patch(CREER, return_value={"payment_id": "pay_1", "client_secret": "s"})
def test_refus_antifraude_ne_prolongent_pas_le_blocage(_mock, client_user):
    _journaliser(client_user, ActionType.PAIEMENT_INITIE, antifraude.TENTATIVES_MAX)
    _journaliser(client_user, ActionType.PAIEMENT_INITIE, 50, result=Result.ECHEC)
    assert antifraude.raison_du_refus(client_user)[0] == antifraude.RAISON_TENTATIVES

    AuditLog.objects.filter(actor=client_user, result=Result.SUCCES).update(
        created_at=timezone.now() - timedelta(hours=2)
    )
    assert antifraude.raison_du_refus(client_user) is None


# ── Échecs répétés ────────────────────────────────────────────────────────────


def test_webhook_echec_rattache_au_client(client_user):
    commande = _commande(client_user)
    assert _webhook_echec(commande).status_code == 200
    echec = AuditLog.objects.get(action=ActionType.PAIEMENT_ECHEC)
    assert echec.actor == client_user


@patch(CREER)
def test_blocage_apres_echecs_repetes(mock_creer, client_user):
    commande = _commande(client_user)
    for _ in range(antifraude.ECHECS_MAX):
        _webhook_echec(commande)

    rep = _payer(_api(client_user), commande)

    assert rep.status_code == 429
    assert rep.data == {"detail": MESSAGE_ANTIFRAUDE}
    assert rep["Retry-After"] == str(24 * 3600)
    mock_creer.assert_not_called()


def test_echecs_anciens_ne_bloquent_plus(client_user):
    _journaliser(
        client_user,
        ActionType.PAIEMENT_ECHEC,
        antifraude.ECHECS_MAX,
        result=Result.ECHEC,
        il_y_a=timedelta(hours=25),
    )
    assert antifraude.raison_du_refus(client_user) is None


def test_echec_sans_commande_connue_non_attribue(client_user):
    """Un avis d'échec qui cite une commande inconnue n'est imputé à personne."""
    commande = _commande(client_user)
    commande_id = commande.id
    commande.delete()
    fantome = Commande(id=commande_id)
    assert _webhook_echec(fantome).status_code == 200
    assert AuditLog.objects.get(action=ActionType.PAIEMENT_ECHEC).actor is None


def test_signature_invalide_non_attribuee(client_user):
    """Les webhooks forgés (signature invalide) ne comptent pour aucun client."""
    payload = b'{"event_id": "evt_x", "event_type": "payment_failed"}'
    APIClient().post(
        URL_WEBHOOK,
        data=payload,
        content_type="application/json",
        HTTP_X_WEBHOOK_SIGNATURE_512="00",
    )
    assert AuditLog.objects.filter(actor=client_user).count() == 0
