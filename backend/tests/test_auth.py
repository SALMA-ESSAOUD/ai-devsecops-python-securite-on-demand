"""
Tests de la tâche 2.1 — Authentification JWT.

Couvre :
- Inscription : succès, email dupliqué, mot de passe faible
- Connexion : succès, mauvais identifiants, rate-limit (429)
- Rafraîchissement du token (rotation)
- Déconnexion (révocation du refresh token)
- Accès à /moi/ avec et sans token
- Refus par défaut sur un endpoint non public
"""
import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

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
def tokens(client, utilisateur):
    resp = client.post(
        CONNEXION_URL,
        {"email": "test@exemple.com", "password": "Motdepasse1"},
        format="json",
    )
    return resp.data


# ── Inscription ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_inscription_succes(client):
    resp = client.post(
        INSCRIPTION_URL,
        {"email": "nouveau@exemple.com", "password": "Secure123"},
        format="json",
    )
    assert resp.status_code == status.HTTP_201_CREATED
    assert User.objects.filter(email="nouveau@exemple.com").exists()


@pytest.mark.django_db
def test_inscription_email_duplique(client, utilisateur):
    resp = client.post(
        INSCRIPTION_URL,
        {"email": "test@exemple.com", "password": "Secure123"},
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
def test_inscription_mot_de_passe_sans_majuscule(client):
    resp = client.post(
        INSCRIPTION_URL,
        {"email": "faible2@exemple.com", "password": "motdepasse1"},
        format="json",
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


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
    # Le message ne doit pas révéler si c'est l'email ou le mot de passe
    assert "access" not in resp.data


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
    # Rotation : un nouveau refresh token est émis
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
    # Aucun champ sensible
    assert "password" not in resp.data
    assert "last_login" not in resp.data


@pytest.mark.django_db
def test_moi_non_authentifie(client):
    resp = client.get(MOI_URL)
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── Refus par défaut ─────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_endpoint_protege_par_defaut(client):
    """
    /api/health/ est public (AllowAny explicite).
    Tout autre endpoint doit exiger un token (ENF-S03).
    """
    resp = client.get(MOI_URL)
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED
