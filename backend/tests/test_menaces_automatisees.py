"""Tests des menaces T02, T13, T14 et T27 du modèle de menaces.

Ces contre-mesures existaient déjà, mais aucun test ne prouvait qu'elles
fonctionnent (statut « Partiel » dans TRACEABILITY.md jusqu'à la v0.5) :

- T02 / T14 : l'ancien refresh token est refusé après une rotation ou une
  déconnexion (vol de jeton, fixation de session) ;
- T13 : un flood de webhooks mal signés est rejeté sans lecture en base ni
  appel à Hyperswitch ;
- T27 : un compte désactivé (départ d'un employé) perd tout de suite l'usage
  de son jeton d'accès et de son refresh token.
"""

import secrets
from unittest.mock import patch

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User
from apps.audit.models import ActionType, AuditLog
from apps.payments.views import WebhookThrottle

pytestmark = pytest.mark.django_db

REFRESH_URL = "/api/auth/refresh/"
DECONNEXION_URL = "/api/auth/deconnexion/"
MOI_URL = "/api/auth/moi/"
WEBHOOK_URL = "/api/payments/webhook/"


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def utilisateur():
    return User.objects.create_user(email="menaces@test.local", password="Motdepasse1")


@pytest.fixture
def jetons(utilisateur):
    refresh = RefreshToken.for_user(utilisateur)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


# ── T02 / T14 : rotation et révocation du refresh token ──────────────────────


def test_t02_t14_ancien_refresh_refuse_apres_rotation(client, jetons):
    """Un refresh volé ne sert plus une fois que le client légitime l'a utilisé."""
    premier = client.post(REFRESH_URL, {"refresh": jetons["refresh"]}, format="json")
    assert premier.status_code == status.HTTP_200_OK
    assert premier.data["refresh"] != jetons["refresh"]

    rejeu = client.post(REFRESH_URL, {"refresh": jetons["refresh"]}, format="json")
    assert rejeu.status_code == status.HTTP_401_UNAUTHORIZED
    assert "access" not in rejeu.data

    # Le nouveau refresh, lui, reste valide.
    suivant = client.post(
        REFRESH_URL, {"refresh": premier.data["refresh"]}, format="json"
    )
    assert suivant.status_code == status.HTTP_200_OK


def test_t02_refresh_refuse_apres_deconnexion(client, jetons):
    """Après la déconnexion, le refresh token est inutilisable."""
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {jetons['access']}")
    sortie = client.post(DECONNEXION_URL, {"refresh": jetons["refresh"]}, format="json")
    assert sortie.status_code == status.HTTP_204_NO_CONTENT

    client.credentials()
    rejeu = client.post(REFRESH_URL, {"refresh": jetons["refresh"]}, format="json")
    assert rejeu.status_code == status.HTTP_401_UNAUTHORIZED


# ── T13 : flood de webhooks invalides ────────────────────────────────────────


def _faux_webhook(client):
    corps = (
        b'{"event_id":"evt_flood","event_type":"payment_succeeded",'
        b'"content":{"object":{}}}'
    )
    return client.post(
        WEBHOOK_URL,
        data=corps,
        content_type="application/json",
        HTTP_X_WEBHOOK_SIGNATURE_512="0" * 128,
    )


def test_t13_flood_webhooks_mal_signes_sans_lecture_ni_appel_api(client, settings):
    """Chaque faux webhook est refusé en 400 avant tout traitement.

    Seuls le compteur de la limite de débit et le journal d'audit (pour
    l'alerte « anomalie de paiement ») sont touchés : aucune commande, aucun
    paiement n'est lu, et l'API Hyperswitch n'est jamais appelée.
    """
    settings.HYPERSWITCH_WEBHOOK_KEY = "cle-webhook-" + secrets.token_hex(24)
    with (
        patch("apps.payments.services.hyperswitch_client.lire_paiement") as lire,
        CaptureQueriesContext(connection) as requetes,
    ):
        for _ in range(20):
            assert _faux_webhook(client).status_code == status.HTTP_400_BAD_REQUEST
        lire.assert_not_called()

    tables_autorisees = ("secondemand_cache", "audit_auditlog")
    for requete in requetes.captured_queries:
        sql = requete["sql"]
        if sql.startswith(("SAVEPOINT", "RELEASE SAVEPOINT")):
            continue
        assert any(table in sql for table in tables_autorisees), sql

    refus = AuditLog.objects.filter(
        action=ActionType.PAIEMENT_ECHEC, target_type="webhook"
    )
    assert refus.count() == 20


def test_t13_webhook_pas_bloque_par_la_limite_anonyme_globale(client, settings):
    """Au-delà de 100 webhooks dans la journée, Hyperswitch doit encore passer.

    Avant la correction, la limite anonyme globale (100/jour) renvoyait 429 au
    101e webhook, et les paiements suivants n'étaient plus confirmés.
    """
    settings.HYPERSWITCH_WEBHOOK_KEY = "cle-webhook-" + secrets.token_hex(24)
    codes = {_faux_webhook(client).status_code for _ in range(110)}
    assert codes == {status.HTTP_400_BAD_REQUEST}


def test_t13_flood_finit_par_etre_limite(client, settings):
    """Un flood dépasse la limite propre au webhook et reçoit 429."""
    settings.HYPERSWITCH_WEBHOOK_KEY = "cle-webhook-" + secrets.token_hex(24)
    with patch.object(WebhookThrottle, "rate", "5/minute"):
        codes = [_faux_webhook(client).status_code for _ in range(7)]
    assert codes[:5] == [status.HTTP_400_BAD_REQUEST] * 5
    assert codes[5:] == [status.HTTP_429_TOO_MANY_REQUESTS] * 2


# ── T27 : départ d'un employé ────────────────────────────────────────────────


def test_t27_compte_desactive_perd_jeton_acces_et_refresh(client, utilisateur, jetons):
    """`is_active = False` coupe l'accès sans attendre l'expiration des jetons."""
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {jetons['access']}")
    assert client.get(MOI_URL).status_code == status.HTTP_200_OK

    utilisateur.is_active = False
    utilisateur.save(update_fields=["is_active"])

    assert client.get(MOI_URL).status_code == status.HTTP_401_UNAUTHORIZED

    client.credentials()
    rejeu = client.post(REFRESH_URL, {"refresh": jetons["refresh"]}, format="json")
    assert rejeu.status_code == status.HTTP_401_UNAUTHORIZED
    assert "access" not in rejeu.data
