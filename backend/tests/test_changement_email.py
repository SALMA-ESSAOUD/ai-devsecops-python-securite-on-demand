"""Changement d'adresse e-mail (EF-06) et envoi des e-mails de compte (EF-05)."""
import importlib
import logging
import time
from unittest.mock import patch

import pytest
from django.core import mail
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import ActionType, AuditLog
from apps.auth.tokens import generate_reset_token, verify_reset_token

pytestmark = pytest.mark.django_db

MDP = "MotdepasseA1"
ANCIEN = "ancien@exemple.com"
NOUVEAU = "nouveau@exemple.com"
DEMANDER = "/api/auth/email/"
CONFIRMER = "/api/auth/email/confirmer/"


@pytest.fixture(autouse=True)
def _cache_vide():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def user():
    return User.objects.create_user(ANCIEN, MDP)


@pytest.fixture
def api(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def _demander(api, email=NOUVEAU, mdp=MDP):
    return api.post(DEMANDER, {"password": mdp, "email": email}, format="json")


def _jeton():
    return mail.outbox[-1].body.split("#jeton=")[1].split()[0]


def _confirmer(jeton):
    return APIClient().post(CONFIRMER, {"jeton": jeton}, format="json")


def test_adresse_changee_seulement_apres_confirmation(api, user):
    assert _demander(api, "Nouveau@Exemple.com").status_code == 200
    assert mail.outbox[0].to == [NOUVEAU]
    user.refresh_from_db()
    assert user.email == ANCIEN

    assert _confirmer(_jeton()).status_code == 200
    user.refresh_from_db()
    assert user.email == NOUVEAU
    assert user.check_password(MDP)
    # L'ancienne adresse est prévenue, sans que la nouvelle y soit citée.
    assert mail.outbox[1].to == [ANCIEN]
    assert NOUVEAU not in mail.outbox[1].body
    assert AuditLog.objects.filter(action=ActionType.EMAIL_MODIFIE, actor=user).exists()


def test_lien_a_usage_unique(api):
    _demander(api)
    jeton = _jeton()
    assert _confirmer(jeton).status_code == 200
    assert _confirmer(jeton).status_code == 400


def test_connexion_exigee():
    assert _demander(APIClient()).status_code == 401


def test_mauvais_mot_de_passe_refuse(api):
    assert _demander(api, mdp="mauvais").status_code == 400
    assert mail.outbox == []


def test_adresse_deja_prise_meme_reponse_sans_envoi(api):
    User.objects.create_user("pris@exemple.com", MDP)
    pris, libre = _demander(api, "pris@exemple.com"), _demander(api)
    assert (pris.status_code, pris.data) == (libre.status_code, libre.data)
    assert [m.to for m in mail.outbox] == [[NOUVEAU]]


def test_adresse_prise_entre_temps(api, user):
    _demander(api)
    User.objects.create_user(NOUVEAU, MDP)
    assert _confirmer(_jeton()).status_code == 400
    user.refresh_from_db()
    assert user.email == ANCIEN


@pytest.mark.parametrize("cas", ["modifie", "expire", "mdp_change", "compte_desactive"])
def test_lien_refuse(api, user, cas):
    _demander(api)
    jeton, maintenant = _jeton(), time.time()
    if cas == "modifie":
        jeton = "A" + jeton[1:]
    elif cas == "expire":
        maintenant += 16 * 60
    elif cas == "mdp_change":
        user.set_password("une autre phrase secrète")
        user.save()
    else:
        user.is_active = False
        user.save()
    with patch("django.core.signing.time.time", return_value=maintenant):
        assert _confirmer(jeton).status_code == 400
    user.refresh_from_db()
    assert user.email == ANCIEN


def test_envois_limites_par_compte(api):
    codes = [_demander(api, f"tiers{i}@exemple.com").status_code for i in range(6)]
    assert codes == [200] * 5 + [429]


def test_ancien_lien_de_mot_de_passe_ferme(api, user):
    """Un lien resté dans l'ancienne boîte ne doit plus ouvrir le compte."""
    lien = generate_reset_token(user)
    _demander(api)
    _confirmer(_jeton())
    user.refresh_from_db()
    assert verify_reset_token(user, lien) is False


# ── Envoi ─────────────────────────────────────────────────────────────────────


def test_reinitialisation_lien_du_site_et_casse_ignoree(user, settings):
    settings.FRONTEND_URL = "https://site.exemple.com"
    APIClient().post(
        "/api/auth/reinitialisation/",
        {"email": "Ancien@Exemple.com"},
        format="json",
        HTTP_HOST="localhost",
    )
    assert mail.outbox[0].to == [ANCIEN]
    assert "https://site.exemple.com/reinitialisation/confirmer#token=" in (
        mail.outbox[0].body
    )


def test_panne_smtp_reponse_identique_et_adresse_absente_des_logs(user, caplog):
    with patch(
        "apps.auth.email.send_mail", side_effect=OSError(f"refus {ANCIEN}")
    ), caplog.at_level(logging.ERROR):
        resp = APIClient().post(
            "/api/auth/reinitialisation/", {"email": ANCIEN}, format="json"
        )
    assert resp.status_code == 200
    assert "OSError" in caplog.text
    assert ANCIEN not in caplog.text


@pytest.mark.parametrize(
    ("actif", "moteur"), [("true", "smtp"), ("false", "dummy"), ("", "dummy")]
)
def test_reglages_smtp(monkeypatch, actif, moteur):
    from config.settings import base

    monkeypatch.setenv("ALERTES_SMTP_ACTIF", actif)
    monkeypatch.setenv("ALERTES_SMTP_HOTE", "smtp.exemple.test:2587")
    monkeypatch.setenv("FRONTEND_URL", "https://site.exemple.com/")
    try:
        reglages = importlib.reload(base)
        assert reglages.EMAIL_BACKEND.split(".")[-2] == moteur
        assert (reglages.EMAIL_HOST, reglages.EMAIL_PORT) == ("smtp.exemple.test", 2587)
        assert reglages.EMAIL_USE_TLS is True
        assert reglages.FRONTEND_URL == "https://site.exemple.com"
    finally:
        monkeypatch.undo()
        importlib.reload(base)
