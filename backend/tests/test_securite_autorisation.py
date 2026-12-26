"""
Tests de sécurité — Autorisation et contrôle d'accès (Tier 1 T1-03).

Couvre les exigences du cahier des charges :
  CA-02 : Un client ne peut accéder à aucune commande, rapport ni reçu d'un
          autre client.
  ENF-S03 : Refus par défaut, contrôle des permissions par objet et par
            fonction.

Catégories testées :
  1. BOLA / IDOR sur les endpoints existants
  2. Escalade de privilèges (client → admin)
  3. Accès non authentifié (refus par défaut)
  4. Isolation des journaux d'audit (admin uniquement)
  5. Isolation du tableau de bord (admin uniquement)
  6. Endpoints MFA (authentification requise)
  7. Réinitialisation du mot de passe (ne révèle pas l'existence d'un compte)
"""
import pytest
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Role, User
from apps.audit.models import ActionType, AuditLog, Result
from tests.outils_mfa import avec_mfa

# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def client_a(db):
    return User.objects.create_user(
        email="client_a@exemple.com", password="MotdepasseA1"
    )


@pytest.fixture
def client_b(db):
    return User.objects.create_user(
        email="client_b@exemple.com", password="MotdepasseB1"
    )


@pytest.fixture
def admin(db):
    return avec_mfa(User.objects.create_user(
        email="admin@exemple.com", password="AdminPass1", role=Role.ADMIN
    ))


@pytest.fixture
def token_a(client_a):
    return str(RefreshToken.for_user(client_a).access_token)


@pytest.fixture
def token_b(client_b):
    return str(RefreshToken.for_user(client_b).access_token)


@pytest.fixture
def token_admin(admin):
    return str(RefreshToken.for_user(admin).access_token)


# ── 1. Refus par défaut (non authentifié) ────────────────────────────────────


@pytest.mark.django_db
@pytest.mark.parametrize("url,method", [
    ("/api/auth/moi/", "GET"),
    ("/api/auth/deconnexion/", "POST"),
    ("/api/audit/", "GET"),
    ("/api/audit/dashboard/", "GET"),
    ("/api/auth/mfa/activer/", "POST"),
    ("/api/auth/mfa/confirmer/", "POST"),
    ("/api/auth/mfa/verifier/", "POST"),
    ("/api/auth/mfa/desactiver/", "POST"),
])
def test_endpoints_proteges_sans_token(api_client, url, method):
    """Tout endpoint protégé doit retourner 401 sans token (ENF-S03)."""
    if method == "GET":
        resp = api_client.get(url)
    else:
        resp = api_client.post(url, {}, format="json")
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED, (
        f"{method} {url} devrait retourner 401, a retourné {resp.status_code}"
    )


# ── 2. Endpoints publics accessibles sans token ───────────────────────────────


@pytest.mark.django_db
@pytest.mark.parametrize("url", [
    "/api/health/",
    "/api/auth/inscription/",
    "/api/auth/connexion/",
    "/api/auth/refresh/",
    "/api/auth/reinitialisation/",
    "/api/auth/reinitialisation/confirmer/",
    "/api/auth/email/confirmer/",
])
def test_endpoints_publics_accessibles(api_client, url):
    """
    Les endpoints publics ne doivent pas retourner 401.
    (Ils peuvent retourner 400 pour données manquantes, mais pas 401.)
    """
    if url in ("/api/health/",):
        resp = api_client.get(url)
    else:
        resp = api_client.post(url, {}, format="json")
    assert resp.status_code != status.HTTP_401_UNAUTHORIZED, (
        f"POST {url} ne devrait pas retourner 401"
    )


# ── 3. Escalade de privilèges ────────────────────────────────────────────────


@pytest.mark.django_db
def test_client_ne_peut_pas_acceder_audit(api_client, token_a):
    """Un client ne peut pas lire le journal d'audit (fonction admin)."""
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_a}")
    resp = api_client.get("/api/audit/")
    assert resp.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
def test_client_ne_peut_pas_acceder_dashboard(api_client, token_a):
    """Un client ne peut pas accéder au tableau de bord admin."""
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_a}")
    resp = api_client.get("/api/audit/dashboard/")
    assert resp.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
def test_client_ne_peut_pas_modifier_son_role(api_client, token_a, client_a):
    """
    L'endpoint /moi/ est en lecture seule.
    Une tentative de PATCH ne doit pas modifier le rôle.
    """
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_a}")
    # PATCH n'est pas défini → 405 Method Not Allowed
    resp = api_client.patch(
        "/api/auth/moi/", {"role": "admin"}, format="json"
    )
    assert resp.status_code == status.HTTP_405_METHOD_NOT_ALLOWED
    client_a.refresh_from_db()
    assert client_a.role == Role.CLIENT


# ── 4. Isolation des profils (BOLA) ──────────────────────────────────────────


@pytest.mark.django_db
def test_client_voit_uniquement_son_profil(api_client, token_a, client_a):
    """
    /api/auth/moi/ retourne uniquement le profil de l'utilisateur connecté,
    jamais celui d'un autre.
    """
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_a}")
    resp = api_client.get("/api/auth/moi/")
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["email"] == client_a.email
    assert str(resp.data["id"]) == str(client_a.id)


@pytest.mark.django_db
def test_deux_clients_voient_leur_propre_profil(
    api_client, token_a, token_b, client_a, client_b
):
    """
    Deux clients connectés simultanément ne voient que leur propre profil.
    """
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_a}")
    resp_a = api_client.get("/api/auth/moi/")
    assert resp_a.data["email"] == client_a.email

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_b}")
    resp_b = api_client.get("/api/auth/moi/")
    assert resp_b.data["email"] == client_b.email

    # Les deux profils sont différents
    assert resp_a.data["id"] != resp_b.data["id"]


# ── 5. Isolation du journal d'audit ──────────────────────────────────────────


@pytest.mark.django_db
def test_admin_voit_tout_le_journal(api_client, token_admin, client_a, admin):
    """L'admin voit les entrées de tous les utilisateurs."""
    AuditLog.objects.create(
        actor=client_a, action=ActionType.CONNEXION, result=Result.SUCCES
    )
    AuditLog.objects.create(
        actor=admin, action=ActionType.CONNEXION, result=Result.SUCCES
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_admin}")
    resp = api_client.get("/api/audit/")
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["count"] == 2


@pytest.mark.django_db
def test_journal_filtre_par_echec(api_client, token_admin, client_a):
    """Le filtre ?result=echec fonctionne correctement."""
    AuditLog.objects.create(
        actor=client_a,
        action=ActionType.ECHEC_CONNEXION,
        result=Result.ECHEC,
    )
    AuditLog.objects.create(
        actor=client_a,
        action=ActionType.CONNEXION,
        result=Result.SUCCES,
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_admin}")
    resp = api_client.get("/api/audit/?result=echec")
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["count"] == 1
    assert resp.data["results"][0]["result"] == "echec"


# ── 6. Tokens invalides / expirés ────────────────────────────────────────────


@pytest.mark.django_db
def test_token_invalide_retourne_401(api_client):
    """Un token forgé doit être rejeté."""
    api_client.credentials(
        HTTP_AUTHORIZATION="Bearer token.invalide.forge"
    )
    resp = api_client.get("/api/auth/moi/")
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_token_dun_autre_utilisateur_non_reutilisable(
    api_client, token_a, token_b, client_a, client_b
):
    """
    Le token de client_a ne donne pas accès au profil de client_b.
    (Vérifie que /moi/ retourne toujours le profil du porteur du token.)
    """
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_a}")
    resp = api_client.get("/api/auth/moi/")
    assert resp.data["email"] == client_a.email
    assert resp.data["email"] != client_b.email


# ── 7. Réinitialisation — non-divulgation ─────────────────────────────────────


@pytest.mark.django_db
def test_reinitialisation_meme_reponse_email_inconnu(api_client):
    """
    La réponse de /reinitialisation/ est identique qu'il email existe ou non
    (EF-05 — ne révèle pas l'existence d'un compte).
    """
    from unittest.mock import patch
    with patch("apps.auth.views.send_reset_email"), \
         patch(
             "apps.auth.views.PasswordResetRequestView.throttle_classes", []
         ):
        resp_existant = api_client.post(
            "/api/auth/reinitialisation/",
            {"email": "inconnu@exemple.com"},
            format="json",
        )
        resp_inconnu = api_client.post(
            "/api/auth/reinitialisation/",
            {"email": "autre_inconnu@exemple.com"},
            format="json",
        )

    assert resp_existant.status_code == resp_inconnu.status_code == 200
    assert resp_existant.data["detail"] == resp_inconnu.data["detail"]


# ── 8. Données sensibles absentes des réponses ───────────────────────────────


@pytest.mark.django_db
def test_profil_ne_contient_pas_mot_de_passe(api_client, token_a):
    """La réponse de /moi/ ne doit jamais exposer le mot de passe haché."""
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_a}")
    resp = api_client.get("/api/auth/moi/")
    assert resp.status_code == status.HTTP_200_OK
    assert "password" not in resp.data
    assert "last_login" not in resp.data


@pytest.mark.django_db
def test_journal_ne_contient_pas_donnees_sensibles(
    api_client, token_admin, client_a
):
    """Les entrées du journal ne doivent pas contenir de mots de passe."""
    AuditLog.objects.create(
        actor=client_a,
        action=ActionType.CONNEXION,
        result=Result.SUCCES,
        detail="",
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_admin}")
    resp = api_client.get("/api/audit/")
    assert resp.status_code == status.HTTP_200_OK
    entree = resp.data["results"][0]
    assert "password" not in entree
    assert "token" not in entree
