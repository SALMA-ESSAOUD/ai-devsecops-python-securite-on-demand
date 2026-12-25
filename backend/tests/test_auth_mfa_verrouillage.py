"""
Tests : connexion en deux étapes avec MFA (EF-03) et verrouillage par compte
(ENF-S02, menace T01).
"""
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.test import APIClient

from apps.accounts.models import AppareilTOTP, Role, User
from apps.audit.models import ActionType, AuditLog, Result
from apps.auth import verrouillage
from apps.auth.mfa import emettre_ticket_mfa, lire_ticket_mfa
from apps.auth.throttles import LoginRateThrottle

pytestmark = pytest.mark.django_db

CONNEXION = "/api/auth/connexion/"
MFA_CONNEXION = "/api/auth/mfa/connexion/"
MDP = "MotdepasseA1"


@pytest.fixture(autouse=True)
def _cache_et_throttle_ip():
    """On isole le verrouillage par compte : le throttle par IP est neutralisé
    (il a ses propres tests dans test_auth.py)."""
    cache.clear()
    with patch.object(LoginRateThrottle, "allow_request", return_value=True):
        yield
    cache.clear()


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def client_user():
    return User.objects.create_user(email="mfa_client@exemple.com", password=MDP)


@pytest.fixture
def admin():
    return User.objects.create_user(
        email="mfa_admin@exemple.com", password=MDP, role=Role.ADMIN
    )


def _activer_mfa(user):
    return TOTPDevice.objects.create(user=user, name="totp", confirmed=True)


def _code(device):
    return f"{totp(device.bin_key, step=device.step, digits=device.digits):06d}"


def _connexion(api, email, mdp=MDP):
    return api.post(CONNEXION, {"email": email, "password": mdp}, format="json")


# ── Connexion sans MFA ────────────────────────────────────────────────────────


def test_sans_mfa_jetons_directs(api, client_user):
    rep = _connexion(api, client_user.email)
    assert rep.status_code == 200
    assert "access" in rep.data and "refresh" in rep.data
    assert "mfa_requis" not in rep.data
    assert "mfa_configuration_requise" not in rep.data


def test_admin_sans_mfa_doit_le_configurer(api, admin):
    rep = _connexion(api, admin.email)
    assert rep.status_code == 200
    assert rep.data["mfa_configuration_requise"] is True


# ── MFA admin exigée par l'API (T25) ─────────────────────────────────────────

UUID_QUELCONQUE = "00000000-0000-4000-8000-000000000000"
FONCTIONS_ADMIN = [
    ("get", "/api/audit/"),
    ("get", "/api/audit/dashboard/"),
    ("get", "/api/catalogue/admin/offres/"),
    ("get", "/api/commandes/admin/"),
    ("get", f"/api/rapports/admin/commandes/{UUID_QUELCONQUE}/"),
    ("post", f"/api/payments/admin/commandes/{UUID_QUELCONQUE}/remboursement/"),
]


def _jeton_apres_mot_de_passe(api, user):
    rep = _connexion(api, user.email)
    assert rep.status_code == 200 and "access" in rep.data
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {rep.data['access']}")


@pytest.mark.parametrize(("methode", "url"), FONCTIONS_ADMIN)
def test_admin_sans_mfa_refuse_sur_toute_fonction_admin(api, admin, methode, url):
    """Avant : le renvoi vers /mfa n'était fait que par l'interface ; un mot
    de passe volé suffisait pour appeler l'API d'administration."""
    _jeton_apres_mot_de_passe(api, admin)
    rep = getattr(api, methode)(url, {}, format="json")
    assert rep.status_code == 403
    assert "deux facteurs" in rep.data["detail"]


@pytest.mark.parametrize(("methode", "url"), FONCTIONS_ADMIN)
def test_admin_avec_mfa_passe_le_controle(api, admin, methode, url):
    _activer_mfa(admin)
    api.force_authenticate(admin)
    rep = getattr(api, methode)(url, {}, format="json")
    assert rep.status_code != 403


def test_admin_sans_mfa_garde_l_acces_a_la_configuration_mfa(api, admin):
    """Le jeton obtenu par mot de passe sert à configurer la MFA, puis les
    fonctions admin s'ouvrent sans nouvelle connexion."""
    _jeton_apres_mot_de_passe(api, admin)
    assert api.get("/api/auth/moi/").status_code == 200
    assert api.post("/api/auth/mfa/activer/").status_code == 200
    device = AppareilTOTP.objects.get(user=admin)
    rep = api.post("/api/auth/mfa/confirmer/", {"code": _code(device)}, format="json")
    assert rep.status_code == 200
    assert api.get("/api/audit/").status_code == 200


def test_client_refuse_sans_message_mfa(api, client_user):
    """Un client reste refusé avec le message standard : on ne lui suggère
    pas qu'activer la MFA ouvrirait l'administration."""
    _jeton_apres_mot_de_passe(api, client_user)
    rep = api.get("/api/audit/")
    assert rep.status_code == 403
    assert "deux facteurs" not in rep.data["detail"]


def test_admin_desactive_refuse_meme_avec_mfa(api, admin):
    _activer_mfa(admin)
    admin.is_active = False
    admin.save()
    api.force_authenticate(admin)
    assert api.get("/api/audit/").status_code == 403


# ── Connexion avec MFA ────────────────────────────────────────────────────────


def test_mfa_active_aucun_jwt_apres_le_mot_de_passe(api, client_user):
    _activer_mfa(client_user)
    rep = _connexion(api, client_user.email)
    assert rep.status_code == 200
    assert rep.data["mfa_requis"] is True
    assert rep.data["mfa_jeton"]
    assert "access" not in rep.data and "refresh" not in rep.data


def test_le_ticket_mfa_n_ouvre_aucune_ressource(api, client_user):
    _activer_mfa(client_user)
    ticket = _connexion(api, client_user.email).data["mfa_jeton"]
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {ticket}")
    assert api.get("/api/auth/moi/").status_code == 401


def test_mfa_code_valide_donne_les_jwt(api, client_user):
    device = _activer_mfa(client_user)
    ticket = _connexion(api, client_user.email).data["mfa_jeton"]
    rep = api.post(
        MFA_CONNEXION, {"mfa_jeton": ticket, "code": _code(device)}, format="json"
    )
    assert rep.status_code == 200
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {rep.data['access']}")
    assert api.get("/api/auth/moi/").data["email"] == client_user.email
    assert AuditLog.objects.filter(
        actor=client_user, detail="connexion avec MFA", result=Result.SUCCES
    ).exists()


def test_mfa_admin_meme_parcours(api, admin):
    device = _activer_mfa(admin)
    rep = _connexion(api, admin.email)
    assert rep.data["mfa_requis"] is True
    rep = api.post(
        MFA_CONNEXION,
        {"mfa_jeton": rep.data["mfa_jeton"], "code": _code(device)},
        format="json",
    )
    assert rep.status_code == 200


def test_mfa_code_faux_refuse_et_journalise(api, client_user):
    _activer_mfa(client_user)
    ticket = _connexion(api, client_user.email).data["mfa_jeton"]
    corps = {"mfa_jeton": ticket, "code": "000000"}
    rep = api.post(MFA_CONNEXION, corps, format="json")
    assert rep.status_code == 400
    assert "access" not in rep.data
    assert AuditLog.objects.filter(
        actor=client_user,
        action=ActionType.ECHEC_CONNEXION,
        target_type="mfa",
    ).exists()


def test_mfa_code_rejoue_refuse(api, client_user):
    device = _activer_mfa(client_user)
    code = _code(device)
    ticket = _connexion(api, client_user.email).data["mfa_jeton"]
    assert api.post(
        MFA_CONNEXION, {"mfa_jeton": ticket, "code": code}, format="json"
    ).status_code == 200
    ticket = _connexion(api, client_user.email).data["mfa_jeton"]
    rep = api.post(MFA_CONNEXION, {"mfa_jeton": ticket, "code": code}, format="json")
    assert rep.status_code == 400


@pytest.mark.parametrize("ticket", ["", "faux", "a.b.c"])
def test_mfa_ticket_invalide(api, ticket):
    corps = {"mfa_jeton": ticket, "code": "123456"}
    rep = api.post(MFA_CONNEXION, corps, format="json")
    assert rep.status_code == 401


def test_ticket_invalide_apres_changement_de_mot_de_passe(client_user):
    ticket = emettre_ticket_mfa(client_user)
    assert lire_ticket_mfa(ticket) == client_user
    client_user.set_password("NouveauMdp9")
    client_user.save()
    assert lire_ticket_mfa(ticket) is None


def test_ticket_expire(client_user):
    ticket = emettre_ticket_mfa(client_user)
    with patch("apps.auth.mfa.DUREE_TICKET_SECONDES", -1):
        assert lire_ticket_mfa(ticket) is None


def test_ticket_compte_desactive(client_user):
    ticket = emettre_ticket_mfa(client_user)
    client_user.is_active = False
    client_user.save()
    assert lire_ticket_mfa(ticket) is None


# ── Verrouillage par compte ───────────────────────────────────────────────────


def test_verrouillage_apres_cinq_echecs_meme_avec_bon_mot_de_passe(api, client_user):
    for _ in range(verrouillage.MAX_ECHECS):
        assert _connexion(api, client_user.email, "Mauvais1").status_code == 400
    rep = _connexion(api, client_user.email)
    assert rep.status_code == 429
    assert "access" not in rep.data
    assert AuditLog.objects.filter(detail="compte temporairement verrouillé").exists()


def test_verrouillage_insensible_a_la_casse(api, client_user):
    for _ in range(verrouillage.MAX_ECHECS):
        _connexion(api, client_user.email.upper(), "Mauvais1")
    assert _connexion(api, client_user.email).status_code == 429


def test_verrouillage_ne_touche_pas_les_autres_comptes(api, client_user):
    autre = User.objects.create_user(email="autre@exemple.com", password=MDP)
    for _ in range(verrouillage.MAX_ECHECS):
        _connexion(api, client_user.email, "Mauvais1")
    assert _connexion(api, autre.email).status_code == 200


def test_compte_inexistant_meme_comportement(api):
    """Pas d'énumération : un email inconnu se verrouille comme un vrai."""
    for _ in range(verrouillage.MAX_ECHECS):
        assert _connexion(api, "fantome@exemple.com", "Mauvais1").status_code == 400
    assert _connexion(api, "fantome@exemple.com", "Mauvais1").status_code == 429


def test_succes_remet_le_compteur_a_zero(api, client_user):
    for _ in range(verrouillage.MAX_ECHECS - 1):
        _connexion(api, client_user.email, "Mauvais1")
    assert _connexion(api, client_user.email).status_code == 200
    for _ in range(verrouillage.MAX_ECHECS - 1):
        _connexion(api, client_user.email, "Mauvais1")
    assert _connexion(api, client_user.email).status_code == 200


def test_codes_totp_faux_comptent_dans_le_verrouillage(api, client_user):
    device = _activer_mfa(client_user)
    ticket = _connexion(api, client_user.email).data["mfa_jeton"]
    for _ in range(verrouillage.MAX_ECHECS):
        api.post(MFA_CONNEXION, {"mfa_jeton": ticket, "code": "000000"}, format="json")
    rep = api.post(
        MFA_CONNEXION, {"mfa_jeton": ticket, "code": _code(device)}, format="json"
    )
    assert rep.status_code == 429
    assert _connexion(api, client_user.email).status_code == 429


def test_compteur_dans_le_cache_partage_entre_workers():
    """Régression : avec LocMemCache, chaque worker gunicorn avait son propre
    compteur et le verrouillage ne se déclenchait pas en production."""
    from django.conf import settings
    from django.db import connection

    assert "locmem" not in settings.CACHES["default"]["BACKEND"].lower()
    verrouillage.enregistrer_echec("partage@exemple.com")
    table = settings.CACHES["default"]["LOCATION"]
    with connection.cursor() as curseur:
        curseur.execute(f"SELECT COUNT(*) FROM {table}")
        assert curseur.fetchone()[0] >= 1


@pytest.mark.parametrize("email", ["mfa_client@exemple.com", "inconnu@exemple.com"])
def test_un_echec_une_seule_entree_d_audit(api, client_user, email):
    """Régression : l'échec était journalisé par la vue ET par le signal
    user_login_failed, ce qui doublait les compteurs et les alertes."""
    _connexion(api, email, "Mauvais1")
    assert (
        AuditLog.objects.filter(
            action=ActionType.ECHEC_CONNEXION, target_id=email
        ).count()
        == 1
    )
