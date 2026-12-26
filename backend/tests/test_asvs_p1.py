"""
Écarts ASVS corrigés sur le périmètre comptes et journal (docs/asvs/).

- jetons fermés au changement de mot de passe et à la déconnexion ;
- jeton de réinitialisation absent des URL envoyées au serveur ;
- règles des mots de passe ; - secret TOTP chiffré ; - audit en ajout seul.
"""
import importlib
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import urlsplit

import pytest
from django.apps import apps
from django.core import mail
from django.core.cache import cache
from django.db import DatabaseError, connection, transaction
from django.utils import timezone
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.test import APIClient

from apps.accounts import chiffrement_totp
from apps.accounts.models import AppareilTOTP, SessionRevoquee, User
from apps.audit.models import ActionType, AuditLog, Result
from apps.auth.throttles import LoginRateThrottle
from apps.auth.tokens import generate_reset_token
from apps.auth.validateurs import mots_de_passe_longs
from tests.outils_audit import vieillir

pytestmark = pytest.mark.django_db

MDP = "MotdepasseA1"
NOUVEAU = "une phrase facile à retenir"
CHANGER = "/api/auth/mot-de-passe/"


@pytest.fixture(autouse=True)
def _sans_throttle_ip():
    cache.clear()
    with patch.object(LoginRateThrottle, "allow_request", return_value=True):
        yield
    cache.clear()


@pytest.fixture
def user():
    return User.objects.create_user("asvs@exemple.com", MDP)


def _api(acces=None):
    api = APIClient()
    if acces:
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {acces}")
    return api


def _post(url, corps, acces=None):
    return _api(acces).post(url, corps, format="json")


def _connexion(mdp=MDP, email="asvs@exemple.com"):
    return _post("/api/auth/connexion/", {"email": email, "password": mdp})


def _acces_ok(jetons):
    return _api(jetons["access"]).get("/api/auth/moi/").status_code


def _refresh(jetons):
    return _post("/api/auth/refresh/", {"refresh": jetons["refresh"]})


# ── Sessions ──────────────────────────────────────────────────────────────────


def test_reinitialisation_ferme_toutes_les_sessions(user):
    session = _connexion().json()
    assert _acces_ok(session) == 200
    resp = _post(
        "/api/auth/reinitialisation/confirmer/",
        {
            "uid": str(user.pk),
            "token": generate_reset_token(user),
            "password": NOUVEAU,
        },
    )
    assert resp.status_code == 200
    assert _acces_ok(session) == 401
    assert _refresh(session).status_code == 401
    assert _acces_ok(_connexion(NOUVEAU).json()) == 200


def test_deconnexion_refuse_aussitot_le_jeton_d_acces(user):
    session, autre = _connexion().json(), _connexion().json()
    resp = _post(
        "/api/auth/deconnexion/", {"refresh": session["refresh"]}, session["access"]
    )
    assert resp.status_code == 204
    assert _acces_ok(session) == 401
    # L'autre appareil reste connecté.
    assert _acces_ok(autre) == 200
    assert _refresh(autre).status_code == 200


def test_deconnexion_ferme_aussi_les_jetons_issus_d_une_rotation(user):
    avant = _connexion().json()
    apres = _refresh(avant).json()
    _post("/api/auth/deconnexion/", {"refresh": apres["refresh"]}, apres["access"])
    assert _acces_ok(avant) == 401
    assert _refresh(apres).status_code == 401


def test_sessions_revoquees_expirees_purgees(user):
    vieille = SessionRevoquee.objects.create(
        sid="00000000-0000-4000-8000-000000000000",
        expire_le=timezone.now() - timedelta(days=1),
    )
    session = _connexion().json()
    _post("/api/auth/deconnexion/", {"refresh": session["refresh"]}, session["access"])
    assert not SessionRevoquee.objects.filter(pk=vieille.pk).exists()
    assert SessionRevoquee.objects.count() == 1


def test_refresh_d_un_compte_supprime_refuse(user):
    session = _connexion().json()
    user.delete()
    assert _refresh(session).status_code == 401


# ── Changement de mot de passe ────────────────────────────────────────────────


def test_changer_ferme_les_autres_sessions_et_garde_celle_ci(user):
    session, autre = _connexion().json(), _connexion().json()
    resp = _post(
        CHANGER, {"password": MDP, "new_password": NOUVEAU}, session["access"]
    )
    assert resp.status_code == 200
    assert _acces_ok(resp.json()) == 200
    assert _acces_ok(session) == _acces_ok(autre) == 401
    assert _connexion(MDP).status_code == 400
    assert _connexion(NOUVEAU).status_code == 200


def test_changer_exige_le_mot_de_passe_actuel(user):
    acces = _connexion().json()["access"]
    corps = {"password": "faux", "new_password": NOUVEAU}
    assert _post(CHANGER, corps, acces).status_code == 400
    assert _post(CHANGER, corps).status_code == 401
    assert AuditLog.objects.filter(
        actor=user, target_type="mot_de_passe", result=Result.ECHEC
    ).exists()


def test_changer_applique_les_regles(user):
    resp = _post(
        CHANGER,
        {"password": MDP, "new_password": "court"},
        _connexion().json()["access"],
    )
    assert resp.status_code == 400
    assert "new_password" in resp.json()
    user.refresh_from_db()
    assert user.check_password(MDP)


@pytest.mark.parametrize("url", [CHANGER, "/api/auth/mfa/desactiver/"])
def test_jeton_vole_ne_permet_pas_de_deviner_le_mot_de_passe(user, url):
    acces = _connexion().json()["access"]
    corps = {"password": "faux", "new_password": NOUVEAU}
    assert [_post(url, corps, acces).status_code for _ in range(6)] == [400] * 5 + [
        429
    ]


# ── Règles des mots de passe ──────────────────────────────────────────────────


def _inscrire(mdp, email="nouveau@exemple.com"):
    return _post("/api/auth/inscription/", {"email": email, "password": mdp})


@pytest.mark.parametrize(
    "mdp",
    [
        "Court1Mdp",
        "Password1",
        "Password1234!",
        "Unbelievable",  # liste des mots de passe longs (V6.2.4)
        "unbelievable2026!",
        "SecOnDemand-2026",
        "nouveau@exemple.com",
        "x9" * 65,
    ],
)
def test_mot_de_passe_refuse(mdp):
    resp = _inscrire(mdp)
    assert resp.status_code == 400
    assert "password" in resp.json()


@pytest.mark.parametrize("mdp", [NOUVEAU, "é漢字😀 correct cheval", "x9" * 64])
def test_mot_de_passe_long_sans_composition_accepte(mdp):
    assert _inscrire(mdp).status_code == 201
    assert _connexion(mdp, "nouveau@exemple.com").status_code == 200


def test_liste_de_mots_de_passe_longs():
    """V6.2.4 : au moins 3 000 mots de passe courants conformes à notre règle."""
    longs = mots_de_passe_longs()
    assert len(longs) >= 3000
    assert all(12 <= len(mdp) <= 128 and mdp == mdp.lower() for mdp in longs)


def test_espaces_conserves():
    assert _inscrire("  phrase entourée  ").status_code == 201
    assert _connexion("phrase entourée", "nouveau@exemple.com").status_code == 400
    assert _connexion("  phrase entourée  ", "nouveau@exemple.com").status_code == 200


# ── Lien de réinitialisation ──────────────────────────────────────────────────


def test_jeton_de_reinitialisation_dans_le_fragment(user):
    _post("/api/auth/reinitialisation/", {"email": user.email})
    lien = next(m for m in mail.outbox[0].body.split() if m.startswith("http"))
    url = urlsplit(lien)
    # Seuls le chemin et la requête partent vers le serveur (journaux nginx).
    assert url.query == ""
    assert url.fragment.startswith("token=")


# ── Secret TOTP ───────────────────────────────────────────────────────────────


def test_secret_totp_chiffre_en_base_et_utilisable(user):
    appareil = AppareilTOTP.objects.create(user=user, name="t", confirmed=True)
    secret = appareil.bin_key
    brut = TOTPDevice.objects.get(pk=appareil.pk).key
    assert brut.startswith("c1:")
    assert secret.hex() not in brut
    ticket = _connexion().json()["mfa_jeton"]
    resp = _post(
        "/api/auth/mfa/connexion/",
        {"mfa_jeton": ticket, "code": f"{totp(secret):06d}"},
    )
    assert resp.status_code == 200


def test_secret_totp_lie_a_son_utilisateur(user):
    autre = User.objects.create_user("autre@exemple.com", MDP)
    source = AppareilTOTP.objects.create(user=user, name="t")
    copie = AppareilTOTP(user=autre, name="t", key=source.key)
    with pytest.raises(chiffrement_totp.SecretIllisible):
        _ = copie.bin_key


def test_rotation_de_la_cle_totp(user, settings):
    settings.TOTP_CLES = "ancienne"
    pk = AppareilTOTP.objects.create(user=user, name="t").pk
    secret = AppareilTOTP.objects.get(pk=pk).bin_key
    settings.TOTP_CLES = "nouvelle,ancienne"
    assert AppareilTOTP.objects.get(pk=pk).bin_key == secret
    settings.TOTP_CLES = "nouvelle"
    # Clé perdue : code refusé, pas d'erreur 500.
    assert AppareilTOTP.objects.get(pk=pk).verify_token(totp(secret)) is False


def test_migration_chiffre_puis_dechiffre_les_secrets_existants(user):
    clair = TOTPDevice.objects.create(user=user, name="t")
    avant = clair.key
    migration = importlib.import_module(
        "apps.accounts.migrations.0003_chiffrer_secrets_totp"
    )
    migration.chiffrer(apps, None)
    assert AppareilTOTP.objects.get(pk=clair.pk).bin_key.hex() == avant
    clair.refresh_from_db()
    assert clair.key.startswith("c1:")
    migration.dechiffrer(apps, None)
    clair.refresh_from_db()
    assert clair.key == avant


# ── Journal d'audit en ajout seul ─────────────────────────────────────────────


@pytest.fixture
def entree(user):
    return AuditLog.objects.create(action=ActionType.CONNEXION, actor=user)


def test_audit_ni_modifiable_ni_supprimable(entree):
    entrees = AuditLog.objects.filter(pk=entree.pk)
    for action in (
        lambda: entrees.update(result=Result.ECHEC),
        lambda: entrees.update(actor=None, detail="falsifié"),
        entrees.delete,
    ):
        with pytest.raises(DatabaseError, match="ajout seul"), transaction.atomic():
            action()
    with (
        pytest.raises(DatabaseError, match="ajout seul"),
        transaction.atomic(),
        connection.cursor() as cursor,
    ):
        cursor.execute("DELETE FROM audit_auditlog")
    assert entrees.get().result == Result.SUCCES


def test_audit_conserve_apres_suppression_du_compte(entree, user):
    user.delete()
    entree.refresh_from_db()
    assert entree.actor is None


def test_audit_entree_de_plus_de_30_jours_purgeable(entree):
    entrees = AuditLog.objects.filter(pk=entree.pk)
    vieillir(entrees, timezone.now() - timedelta(days=31))
    assert entrees.delete()[0] == 1
