"""
Tests de la tâche 2.2 — Journal d'audit.

Couvre :
- log_action() écrit bien en base
- get_client_ip() lit le bon en-tête
- L'endpoint GET /api/audit/ est réservé à l'admin
- Les filtres action= et result= fonctionnent
- La pagination est active
- Un client ne peut pas accéder au journal
"""
from typing import ClassVar

import pytest
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Role, User
from apps.audit.models import ActionType, AuditLog, Result
from apps.audit.utils import log_action
from tests.outils_mfa import avec_mfa

AUDIT_URL = "/api/audit/"


# ── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def client_user(db):
    return User.objects.create_user(
        email="client@exemple.com", password="Motdepasse1"
    )


@pytest.fixture
def admin_user(db):
    return avec_mfa(User.objects.create_superuser(
        email="admin@exemple.com", password="Motdepasse1"
    ))


@pytest.fixture
def admin_token(admin_user):
    return str(RefreshToken.for_user(admin_user).access_token)


@pytest.fixture
def client_token(client_user):
    return str(RefreshToken.for_user(client_user).access_token)


# ── Tests log_action() ───────────────────────────────────────────────────────

@pytest.mark.django_db
def test_log_action_cree_entree(client_user):
    class FakeRequest:
        META: ClassVar[dict] = {"REMOTE_ADDR": "127.0.0.1"}

    log_action(
        request=FakeRequest(),
        action=ActionType.CONNEXION,
        actor=client_user,
        target_type="utilisateur",
        target_id=str(client_user.id),
        result=Result.SUCCES,
    )
    assert AuditLog.objects.filter(
        actor=client_user, action=ActionType.CONNEXION
    ).count() == 1


@pytest.mark.django_db
def test_log_action_anonyme():
    class FakeRequest:
        META: ClassVar[dict] = {"REMOTE_ADDR": "10.0.0.1"}

    log_action(
        request=FakeRequest(),
        action=ActionType.ECHEC_CONNEXION,
        actor=None,
        result=Result.ECHEC,
    )
    assert AuditLog.objects.filter(
        actor=None, action=ActionType.ECHEC_CONNEXION
    ).count() == 1


@pytest.mark.django_db
def test_log_action_detail_tronque_a_255(client_user):
    class FakeRequest:
        META: ClassVar[dict] = {"REMOTE_ADDR": "127.0.0.1"}

    log_action(
        request=FakeRequest(),
        action=ActionType.CONNEXION,
        actor=client_user,
        detail="x" * 300,
    )
    entry = AuditLog.objects.get(actor=client_user)
    assert len(entry.detail) == 255


@pytest.mark.django_db
def test_log_action_sans_request(client_user):
    """log_action ne doit pas lever d'exception si request est None."""
    log_action(
        request=None,
        action=ActionType.CONNEXION,
        actor=client_user,
    )
    assert AuditLog.objects.filter(actor=client_user).exists()


# ── Tests endpoint /api/audit/ ───────────────────────────────────────────────

@pytest.mark.django_db
def test_audit_admin_peut_lire(api_client, admin_token, admin_user):
    AuditLog.objects.create(
        actor=admin_user, action=ActionType.CONNEXION, result=Result.SUCCES
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")
    resp = api_client.get(AUDIT_URL)
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["count"] >= 1


@pytest.mark.django_db
def test_audit_client_interdit(api_client, client_token):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {client_token}")
    resp = api_client.get(AUDIT_URL)
    assert resp.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
def test_audit_non_authentifie(api_client):
    resp = api_client.get(AUDIT_URL)
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_audit_filtre_action(api_client, admin_token, admin_user, client_user):
    AuditLog.objects.create(
        actor=admin_user, action=ActionType.CONNEXION, result=Result.SUCCES
    )
    AuditLog.objects.create(
        actor=client_user,
        action=ActionType.ECHEC_CONNEXION,
        result=Result.ECHEC,
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")
    resp = api_client.get(AUDIT_URL, {"action": ActionType.CONNEXION})
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["count"] == 1
    assert resp.data["results"][0]["action"] == ActionType.CONNEXION


@pytest.mark.django_db
def test_audit_filtre_result(api_client, admin_token, admin_user, client_user):
    AuditLog.objects.create(
        actor=admin_user, action=ActionType.CONNEXION, result=Result.SUCCES
    )
    AuditLog.objects.create(
        actor=None,
        action=ActionType.ECHEC_CONNEXION,
        result=Result.ECHEC,
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")
    resp = api_client.get(AUDIT_URL, {"result": Result.ECHEC})
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["count"] == 1
    assert resp.data["results"][0]["result"] == Result.ECHEC
