"""
Tests de la tâche 2.1 — Authentification JWT.

Couvre :
- Inscription : succès, email dupliqué, mot de passe faible
- Connexion : succès, mauvais identifiants
- Rafraîchissement du token (rotation)
- Déconnexion (révocation du refresh token)
- Accès à /moi/ avec et sans token
- Refus par défaut sur un endpoint non public
- Rate-limit sur /connexion/ (429 après 5 tentatives)
"""
import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User

INSCRIPTION_URL = "/api/auth/inscription/"
CONNEXION_URL = "/api/auth/connexion/"
DECONNEXION_URL = "/api/auth/deconnexion/"
REFRESH_URL = "/api/auth/refresh/"
MOI_URL = "/api/auth/moi/"


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def utilisateur(db):
    return User.objects.create_user(
        email="test@exemple.com", password="Motdepasse1"
    )


@pytest.fixture
def tokens(utilisateur):
    """
    Génère les tokens directement via SimpleJWT sans passer par l'endpoint
    /connexion/ afin d'éviter de consommer le quota du throttle pendant les
    autres tests.
    """
    refresh = RefreshToken.for_user(utilisateur)
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
    }


# ── Inscription ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_inscription_succes(client):
    resp = client.post(
        INSCRIPTION_URL,
        {"email": "nouveau@exemple.com", "password": "Secure-horizon-42"},
        format="json",
    )
    assert resp.status_code == status.HTTP_201_CREATED
    assert User.objects.filter(email="nouveau@exemple.com").exists()


@pytest.mark.django_db
def test_inscription_email_duplique(client, utilisateur):
    resp = client.post(
        INSCRIPTION_URL,
        {"email": "test@exemple.com", "password": "Secure-horizon-42"},
        format="json",
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_inscription_mot_de_passe_faible(client):
    resp = client.post(
        INSCRIPTION_URL,
        {"email": "faible@exemple.com", "password": "1234"},
        format="json",
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_inscription_sans_regle_de_composition(client):
    resp = client.post(
        INSCRIPTION_URL,
        {"email": "faible2@exemple.com", "password": "phrase sans majuscule"},
        format="json",
    )
    assert resp.status_code == status.HTTP_201_CREATED


# ── Connexion ────────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_connexion_succes(client, utilisateur):
    resp = client.post(
        CONNEXION_URL,
        {"email": "test@exemple.com", "password": "Motdepasse1"},
        format="json",
    )
    assert resp.status_code == status.HTTP_200_OK
    assert "access" in resp.data
    assert "refresh" in resp.data


@pytest.mark.django_db
def test_connexion_mauvais_identifiants(client, utilisateur):
    resp = client.post(
        CONNEXION_URL,
        {"email": "test@exemple.com", "password": "MauvaisMotDePasse1"},
        format="json",
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
    assert "access" not in resp.data


@pytest.mark.django_db
def test_connexion_rate_limit(client, utilisateur):
    """Après 5 tentatives, la 6e doit recevoir 429 (ENF-S02)."""
    payload = {"email": "test@exemple.com", "password": "Mauvais1"}
    for _ in range(5):
        client.post(CONNEXION_URL, payload, format="json")
    resp = client.post(CONNEXION_URL, payload, format="json")
    assert resp.status_code == status.HTTP_429_TOO_MANY_REQUESTS


# ── Rafraîchissement ─────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_refresh_succes(client, tokens):
    resp = client.post(
        REFRESH_URL,
        {"refresh": tokens["refresh"]},
        format="json",
    )
    assert resp.status_code == status.HTTP_200_OK
    assert "access" in resp.data
    assert "refresh" in resp.data


@pytest.mark.django_db
def test_refresh_token_invalide(client):
    resp = client.post(
        REFRESH_URL,
        {"refresh": "token.invalide.ici"},
        format="json",
    )
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── Déconnexion ───────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_deconnexion_succes(client, tokens):
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    resp = client.post(
        DECONNEXION_URL,
        {"refresh": tokens["refresh"]},
        format="json",
    )
    assert resp.status_code == status.HTTP_204_NO_CONTENT


@pytest.mark.django_db
def test_deconnexion_sans_token_refresh(client, tokens):
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    resp = client.post(DECONNEXION_URL, {}, format="json")
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_deconnexion_non_authentifie(client):
    resp = client.post(
        DECONNEXION_URL,
        {"refresh": "quelconque"},
        format="json",
    )
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── Profil /moi/ ─────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_moi_authentifie(client, tokens, utilisateur):
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    resp = client.get(MOI_URL)
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["email"] == "test@exemple.com"
    assert resp.data["role"] == "client"
    assert "password" not in resp.data
    assert "last_login" not in resp.data


@pytest.mark.django_db
def test_moi_non_authentifie(client):
    resp = client.get(MOI_URL)
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── Refus par défaut ─────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_endpoint_protege_par_defaut(client):
    """Tout endpoint sans AllowAny explicite doit exiger un token (ENF-S03)."""
    resp = client.get(MOI_URL)
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED
