"""
Tests MFA TOTP (tâche 2.7 — EF-03).

Couvre :
- Activation : génère le QR code
- Confirmation : valide le premier code
- Vérification : valide un code après activation
- Désactivation : supprime le device
- Accès refusé sans authentification
"""
import pytest
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User

ACTIVER_URL = "/api/auth/mfa/activer/"
CONFIRMER_URL = "/api/auth/mfa/confirmer/"
VERIFIER_URL = "/api/auth/mfa/verifier/"
DESACTIVER_URL = "/api/auth/mfa/desactiver/"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def utilisateur(db):
    return User.objects.create_user(
        email="mfa@exemple.com", password="Motdepasse1"
    )


@pytest.fixture
def token_acces(utilisateur):
    return str(RefreshToken.for_user(utilisateur).access_token)


@pytest.fixture
def client_auth(api_client, token_acces):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_acces}")
    return api_client


# ── Activation ────────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_activer_genere_qr(client_auth):
    resp = client_auth.post(ACTIVER_URL)
    assert resp.status_code == status.HTTP_200_OK
    assert "qr_code" in resp.data
    assert resp.data["qr_code"].startswith("data:image/svg+xml;base64,")


@pytest.mark.django_db
def test_activer_deux_fois_interdit(client_auth, utilisateur):
    # Crée un device déjà confirmé
    TOTPDevice.objects.create(
        user=utilisateur, name="test", confirmed=True
    )
    resp = client_auth.post(ACTIVER_URL)
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_activer_non_authentifie(api_client):
    resp = api_client.post(ACTIVER_URL)
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── Confirmation ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_confirmer_mauvais_code(client_auth, utilisateur):
    TOTPDevice.objects.create(
        user=utilisateur, name="test", confirmed=False
    )
    resp = client_auth.post(CONFIRMER_URL, {"code": "000000"}, format="json")
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_confirmer_sans_device(client_auth):
    resp = client_auth.post(CONFIRMER_URL, {"code": "123456"}, format="json")
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_confirmer_bon_code(client_auth, utilisateur):
    device = TOTPDevice.objects.create(
        user=utilisateur, name="test", confirmed=False
    )
    # Génère le vrai code TOTP
    import struct
    import time
    import hmac
    import hashlib
    counter = int(time.time()) // 30
    key = device.bin_key
    msg = struct.pack(">Q", counter)
    h = hmac.new(key, msg, hashlib.sha1).digest()
    offset = h[-1] & 0x0F
    code = str(
        (struct.unpack(">I", h[offset: offset + 4])[0] & 0x7FFFFFFF) % 10**6
    ).zfill(6)
    resp = client_auth.post(CONFIRMER_URL, {"code": code}, format="json")
    assert resp.status_code == status.HTTP_200_OK
    device.refresh_from_db()
    assert device.confirmed is True


# ── Vérification ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_verifier_sans_device(client_auth):
    resp = client_auth.post(VERIFIER_URL, {"code": "123456"}, format="json")
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_verifier_mauvais_code(client_auth, utilisateur):
    TOTPDevice.objects.create(
        user=utilisateur, name="test", confirmed=True
    )
    resp = client_auth.post(VERIFIER_URL, {"code": "000000"}, format="json")
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


# ── Désactivation ─────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_desactiver_succes(client_auth, utilisateur):
    TOTPDevice.objects.create(
        user=utilisateur, name="test", confirmed=True
    )
    resp = client_auth.post(
        DESACTIVER_URL, {"password": "Motdepasse1"}, format="json"
    )
    assert resp.status_code == status.HTTP_200_OK
    assert TOTPDevice.objects.filter(user=utilisateur).count() == 0


@pytest.mark.django_db
def test_desactiver_mauvais_mdp(client_auth, utilisateur):
    TOTPDevice.objects.create(
        user=utilisateur, name="test", confirmed=True
    )
    resp = client_auth.post(
        DESACTIVER_URL, {"password": "MauvaisMotDePasse1"}, format="json"
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
    assert TOTPDevice.objects.filter(user=utilisateur).count() == 1
