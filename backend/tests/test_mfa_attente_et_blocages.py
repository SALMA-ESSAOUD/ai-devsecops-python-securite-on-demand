"""
Tests : attente imposée par django-otp après des codes TOTP faux, secret
illisible à l'activation, et connexions bloquées par IP comptées (T01).
"""
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.utils import timezone
from django_otp.oath import totp
from prometheus_client import REGISTRY
from rest_framework.test import APIClient

from apps.accounts.models import AppareilTOTP, Role, User
from apps.auth.mfa import emettre_ticket_mfa
from apps.auth.throttles import LoginRateThrottle

pytestmark = pytest.mark.django_db

CONNEXION = "/api/auth/connexion/"
MFA_CONNEXION = "/api/auth/mfa/connexion/"
ACTIVER = "/api/auth/mfa/activer/"
CONFIRMER = "/api/auth/mfa/confirmer/"
VERIFIER = "/api/auth/mfa/verifier/"


@pytest.fixture(autouse=True)
def _cache_vide():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def admin():
    return User.objects.create_user(
        email="attente@exemple.com", password="MotdepasseA1", role=Role.ADMIN
    )


@pytest.fixture
def session(admin):
    api = APIClient()
    api.force_authenticate(admin)
    return api


def _code(appareil):
    return f"{totp(appareil.bin_key):06d}"


def _appareil(user, confirmed, echecs=0):
    return AppareilTOTP.objects.create(
        user=user,
        name="totp",
        confirmed=confirmed,
        throttling_failure_count=echecs,
        throttling_failure_timestamp=timezone.now() if echecs else None,
    )


def _bloquees():
    return REGISTRY.get_sample_value(
        "secondemand_auth_login_total", {"result": "bloque"}
    )


def test_activation_bon_code_accepte_apres_des_echecs(session, admin):
    """Dix codes faux imposaient plus de 8 minutes d'attente, sans le dire."""
    appareil = _appareil(admin, confirmed=False, echecs=10)
    rep = session.post(CONFIRMER, {"code": _code(appareil)}, format="json")
    assert rep.status_code == 200
    appareil.refresh_from_db()
    assert appareil.confirmed is True


def test_activation_code_faux_toujours_refuse(session, admin):
    appareil = _appareil(admin, confirmed=False)
    faux = f"{(int(_code(appareil)) + 1) % 1_000_000:06d}"
    rep = session.post(CONFIRMER, {"code": faux}, format="json")
    assert rep.status_code == 400
    assert "SecOnDemand" in rep.data["detail"]
    appareil.refresh_from_db()
    assert appareil.confirmed is False


def test_activation_secret_illisible_regenere(session, admin, settings):
    ancien = _appareil(admin, confirmed=False)
    settings.SECRET_KEY = "une-autre-cle-" + "x" * 50
    rep = session.post(ACTIVER)
    assert rep.status_code == 200
    nouveau = AppareilTOTP.objects.get(user=admin)
    assert nouveau.pk != ancien.pk
    assert len(nouveau.bin_key) == 20


def test_emetteur_dans_le_qr_code(admin):
    assert "issuer=SecOnDemand" in _appareil(admin, confirmed=False).config_url


def test_connexion_attente_annoncee_puis_code_accepte(admin):
    appareil = _appareil(admin, confirmed=True, echecs=4)  # 8 s d'attente
    corps = {"mfa_jeton": emettre_ticket_mfa(admin), "code": _code(appareil)}
    with patch.object(LoginRateThrottle, "allow_request", return_value=True):
        rep = APIClient().post(MFA_CONNEXION, corps, format="json")
        assert rep.status_code == 429
        assert 1 <= int(rep["Retry-After"]) <= 8
        assert "access" not in rep.data

        # Une fois l'attente écoulée, le même code ouvre la session.
        AppareilTOTP.objects.filter(pk=appareil.pk).update(
            throttling_failure_timestamp=timezone.now() - timedelta(seconds=9)
        )
        rep = APIClient().post(MFA_CONNEXION, corps, format="json")
    assert rep.status_code == 200
    assert "access" in rep.data


def test_verification_attente_annoncee(session, admin):
    appareil = _appareil(admin, confirmed=True, echecs=4)
    rep = session.post(VERIFIER, {"code": _code(appareil)}, format="json")
    assert rep.status_code == 429
    assert "Réessayez dans" in rep.data["detail"]


def test_connexions_bloquees_par_ip_comptees():
    """Écart 7 du scénario 4.3 : 5 échecs puis 7 blocages, tous comptés."""
    avant = _bloquees()
    corps = {"email": "victime@exemple.com", "password": "faux"}
    codes = [
        APIClient().post(CONNEXION, corps, format="json").status_code
        for _ in range(12)
    ]
    assert codes == [400] * 5 + [429] * 7
    assert _bloquees() == avant + 7


def test_reinitialisation_bloquee_non_comptee_comme_connexion():
    avant = _bloquees()
    with patch.object(LoginRateThrottle, "allow_request", return_value=False), \
            patch.object(LoginRateThrottle, "wait", return_value=60):
        rep = APIClient().post(
            "/api/auth/reinitialisation/", {"email": "a@exemple.com"}, format="json"
        )
    assert rep.status_code == 429
    assert _bloquees() == avant
