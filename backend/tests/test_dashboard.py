"""
Tests du tableau de bord administrateur (EF-20).
"""
import pytest
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Role, User
from apps.audit.models import ActionType, AuditLog, Result
from tests.outils_mfa import avec_mfa

DASHBOARD_URL = "/api/audit/dashboard/"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def admin(db):
    return avec_mfa(User.objects.create_superuser(
        email="admin@exemple.com", password="Admin1234"
    ))


@pytest.fixture
def client_user(db):
    return User.objects.create_user(
        email="client@exemple.com", password="Client1234"
    )


@pytest.fixture
def admin_token(admin):
    return str(RefreshToken.for_user(admin).access_token)


@pytest.fixture
def client_token(client_user):
    return str(RefreshToken.for_user(client_user).access_token)


@pytest.mark.django_db
def test_dashboard_admin_ok(api_client, admin_token):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")
    resp = api_client.get(DASHBOARD_URL)
    assert resp.status_code == status.HTTP_200_OK
    assert "alertes" in resp.data
    assert "compteurs_actions" in resp.data
    assert "journal_recent" in resp.data
    assert resp.data["periode"] == "24h"


@pytest.mark.django_db
def test_dashboard_client_interdit(api_client, client_token):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {client_token}")
    resp = api_client.get(DASHBOARD_URL)
    assert resp.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
def test_dashboard_non_authentifie(api_client):
    resp = api_client.get(DASHBOARD_URL)
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_dashboard_compteurs(api_client, admin_token, admin):
    # Crée des entrées d'audit
    AuditLog.objects.create(
        actor=admin,
        action=ActionType.ECHEC_CONNEXION,
        result=Result.ECHEC,
    )
    AuditLog.objects.create(
        actor=admin,
        action=ActionType.ECHEC_CONNEXION,
        result=Result.ECHEC,
    )
    AuditLog.objects.create(
        actor=admin,
        action=ActionType.PAIEMENT_CONFIRME,
        result=Result.SUCCES,
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")
    resp = api_client.get(DASHBOARD_URL)
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["alertes"]["echecs_authentification"] == 2
    assert resp.data["alertes"]["paiements_confirmes"] == 1
    assert len(resp.data["journal_recent"]) == 3
