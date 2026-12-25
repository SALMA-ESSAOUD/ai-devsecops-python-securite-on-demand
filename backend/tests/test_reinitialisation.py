"""
Tests de la réinitialisation du mot de passe (EF-05).

Couvre :
- Demande avec email existant → 200 (même réponse)
- Demande avec email inconnu → 200 (même réponse, ne révèle pas l'existence)
- Token valide → changement du mot de passe
- Token invalide → 400
- Token expiré → 400
- Ancien token invalidé après changement de mot de passe
"""
import time
from unittest.mock import patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.auth.tokens import generate_reset_token, verify_reset_token

REINIT_URL = "/api/auth/reinitialisation/"
CONFIRMER_URL = "/api/auth/reinitialisation/confirmer/"


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def utilisateur(db):
    return User.objects.create_user(
        email="test@exemple.com", password="Motdepasse1"
    )


# ── Demande de réinitialisation ───────────────────────────────────────────────

@pytest.mark.django_db
def test_demande_email_existant(client, utilisateur):
    with patch("apps.auth.views.send_reset_email") as mock_email, \
         patch("apps.auth.views.PasswordResetRequestView.throttle_classes", []):
        resp = client.post(
            REINIT_URL, {"email": "test@exemple.com"}, format="json"
        )
    assert resp.status_code == status.HTTP_200_OK
    assert "lien" in resp.data["detail"].lower()
    mock_email.assert_called_once()


@pytest.mark.django_db
def test_demande_email_inconnu(client, db):
    """Ne doit pas révéler que l'email n'existe pas."""
    with patch("apps.auth.views.send_reset_email") as mock_email, \
         patch("apps.auth.views.PasswordResetRequestView.throttle_classes", []):
        resp = client.post(
            REINIT_URL, {"email": "inconnu@exemple.com"}, format="json"
        )
    assert resp.status_code == status.HTTP_200_OK
    assert "lien" in resp.data["detail"].lower()
    mock_email.assert_not_called()


# ── Vérification du token ─────────────────────────────────────────────────────

@pytest.mark.django_db
def test_token_valide(utilisateur):
    token = generate_reset_token(utilisateur)
    assert verify_reset_token(utilisateur, token) is True


@pytest.mark.django_db
def test_token_invalide(utilisateur):
    assert verify_reset_token(utilisateur, "mauvais:token") is False


@pytest.mark.django_db
def test_token_expire(utilisateur):
    """Simule un token généré il y a 16 minutes."""
    old_timestamp = int(time.time()) - (16 * 60)
    from apps.auth.tokens import _signature
    sig = _signature(utilisateur, old_timestamp)
    token = f"{old_timestamp}:{sig}"
    assert verify_reset_token(utilisateur, token) is False


@pytest.mark.django_db
def test_token_invalide_apres_changement_mdp(utilisateur):
    """Le token doit être invalidé après changement du mot de passe."""
    token = generate_reset_token(utilisateur)
    utilisateur.set_password("NouveauMdp-2026")
    utilisateur.save()
    assert verify_reset_token(utilisateur, token) is False


# ── Confirmation ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_confirmer_succes(client, utilisateur):
    token = generate_reset_token(utilisateur)
    resp = client.post(
        CONFIRMER_URL,
        {"uid": str(utilisateur.pk), "token": token, "password": "NouveauMdp-2026"},
        format="json",
    )
    assert resp.status_code == status.HTTP_200_OK
    utilisateur.refresh_from_db()
    assert utilisateur.check_password("NouveauMdp-2026")


@pytest.mark.django_db
def test_confirmer_mauvais_token(client, utilisateur):
    resp = client.post(
        CONFIRMER_URL,
        {
            "uid": str(utilisateur.pk),
            "token": "mauvais:token",
            "password": "NouveauMdp-2026",
        },
        format="json",
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_confirmer_uid_inconnu(client, db):
    resp = client.post(
        CONFIRMER_URL,
        {
            "uid": "00000000-0000-0000-0000-000000000000",
            "token": "x:y",
            "password": "NouveauMdp-2026",
        },
        format="json",
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_confirmer_mot_de_passe_faible(client, utilisateur):
    token = generate_reset_token(utilisateur)
    resp = client.post(
        CONFIRMER_URL,
        {"uid": str(utilisateur.pk), "token": token, "password": "faible"},
        format="json",
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
