"""Tests de sécurité de l'API de suivi des missions (EF-09 — P3).

Couvre : API5 (fonctions d'administration), ENF-S03 (refus par défaut),
T05 (falsification d'état), transitions concurrentes, journal d'audit.
"""

import uuid

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Role, User
from apps.audit.models import ActionType, AuditLog, Result
from apps.catalogue.models import Offre
from apps.missions.models import Commande, EtatCommande
from tests.outils_mfa import avec_mfa

pytestmark = pytest.mark.django_db

E = EtatCommande
URL = "/api/commandes/admin/"


@pytest.fixture(autouse=True)
def _vider_cache():
    cache.clear()
    yield
    cache.clear()


def _api(user=None):
    api = APIClient()
    if user is not None:
        token = RefreshToken.for_user(user).access_token
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return api


@pytest.fixture
def client_a():
    return User.objects.create_user(email="a@exemple.com", password="MotdepasseA1")


@pytest.fixture
def admin():
    return avec_mfa(User.objects.create_user(
        email="admin@exemple.com", password="AdminPass1", role=Role.ADMIN
    ))


def _commande(client, valeur="cible.com"):
    return Commande.objects.creer(
        client=client,
        offre=Offre.objects.get(slug="audit-cloud"),
        perimetre_type="domaine",
        perimetre_valeur=valeur,
    )


@pytest.fixture
def commande(client_a):
    return _commande(client_a)


@pytest.fixture
def commande_payee(commande):
    commande.marquer_payee()
    return commande


def _transition(api, commande, etat):
    return api.post(f"{URL}{commande.pk}/transition/", {"etat": etat}, format="json")


# ── Contrôle d'accès (API5) ───────────────────────────────────────────────────


@pytest.mark.parametrize("acteur", ["anonyme", "client"])
def test_endpoints_admin_refuses_aux_non_admins(client_a, commande_payee, acteur):
    api = _api() if acteur == "anonyme" else _api(client_a)
    attendu = 401 if acteur == "anonyme" else 403
    assert api.get(URL).status_code == attendu
    assert api.get(f"{URL}{commande_payee.pk}/").status_code == attendu
    assert _transition(api, commande_payee, E.EN_COURS).status_code == attendu
    commande_payee.refresh_from_db()
    assert commande_payee.etat == E.PAYEE


def test_client_ne_peut_pas_faire_avancer_sa_propre_commande(client_a, commande_payee):
    """Même propriétaire, le client n'a pas la fonction d'administration."""
    assert _transition(_api(client_a), commande_payee, E.EN_COURS).status_code == 403


def test_admin_desactive_refuse(admin, commande_payee):
    api = _api(admin)
    admin.is_active = False
    admin.save()
    assert _transition(api, commande_payee, E.EN_COURS).status_code == 401


# ── Consultation ──────────────────────────────────────────────────────────────


def test_admin_voit_toutes_les_commandes(admin, client_a):
    autre = User.objects.create_user(email="b@exemple.com", password="MotdepasseB1")
    _commande(client_a)
    _commande(autre)
    rep = _api(admin).get(URL)
    assert rep.status_code == 200
    assert rep.data["count"] == 2
    assert {c["client_email"] for c in rep.data["results"]} == {
        "a@exemple.com",
        "b@exemple.com",
    }


def test_admin_detail_indique_la_transition_possible(admin, commande_payee):
    rep = _api(admin).get(f"{URL}{commande_payee.pk}/")
    assert rep.status_code == 200
    assert rep.data["transition_possible"] == E.EN_COURS


def test_detail_n_expose_aucun_secret(admin, commande):
    rep = _api(admin).get(f"{URL}{commande.pk}/")
    assert not {"password", "client"} & set(rep.data)


def test_filtre_par_etat(admin, client_a, commande_payee):
    _commande(client_a, "autre.com")
    rep = _api(admin).get(URL, {"etat": E.PAYEE})
    assert [c["id"] for c in rep.data["results"]] == [str(commande_payee.pk)]


def test_filtre_par_client(admin, client_a, commande):
    autre = User.objects.create_user(email="b@exemple.com", password="MotdepasseB1")
    _commande(autre)
    rep = _api(admin).get(URL, {"client": str(client_a.pk)})
    assert [c["id"] for c in rep.data["results"]] == [str(commande.pk)]


@pytest.mark.parametrize(
    "filtre",
    [
        {"etat": "inconnu"},
        {"etat": "payee' OR '1'='1"},
        {"client": "1"},
        {"client": "' OR 1=1--"},
    ],
)
def test_filtres_invalides_refuses(admin, filtre):
    assert _api(admin).get(URL, filtre).status_code == 400


def test_commande_inexistante(admin):
    assert _api(admin).get(f"{URL}{uuid.uuid4()}/").status_code == 404


# ── Transitions (EF-09, T05) ──────────────────────────────────────────────────


def test_demarrage_par_admin(admin, commande_payee):
    rep = _transition(_api(admin), commande_payee, E.EN_COURS)
    assert rep.status_code == 200
    assert rep.data["etat"] == E.EN_COURS
    # Étape suivante : dépôt du rapport, pas une transition directe.
    assert rep.data["transition_possible"] is None
    assert rep.data["rapport_attendu"] is True
    assert (
        AuditLog.objects.filter(
            action=ActionType.ETAT_MISSION, actor=admin, result=Result.SUCCES
        ).count()
        == 1
    )


def test_livraison_par_transition_refusee(admin, commande_payee):
    api = _api(admin)
    _transition(api, commande_payee, E.EN_COURS)
    assert _transition(api, commande_payee, E.LIVREE).status_code == 409


@pytest.mark.parametrize("etat", [E.PAYEE, E.LIVREE, E.CLOTUREE, E.EN_ATTENTE_PAIEMENT])
def test_transition_invalide_conflit(admin, commande_payee, etat):
    rep = _transition(_api(admin), commande_payee, etat)
    assert rep.status_code == 409
    commande_payee.refresh_from_db()
    assert commande_payee.etat == E.PAYEE
    assert AuditLog.objects.filter(
        action=ActionType.ETAT_MISSION, actor=admin, result=Result.ECHEC
    ).exists()


def test_admin_ne_peut_pas_marquer_payee(admin, commande):
    """Le paiement n'est confirmé que par le webhook signé (EF-15)."""
    assert _transition(_api(admin), commande, E.PAYEE).status_code == 409
    commande.refresh_from_db()
    assert commande.etat == E.EN_ATTENTE_PAIEMENT


def test_double_soumission_refusee(admin, commande_payee):
    api = _api(admin)
    assert _transition(api, commande_payee, E.EN_COURS).status_code == 200
    assert _transition(api, commande_payee, E.EN_COURS).status_code == 409


@pytest.mark.parametrize(
    "corps",
    [
        {},
        {"etat": "gratuite"},
        {"etat": E.EN_COURS, "montant_centimes": 1},
        {"etat": E.EN_COURS, "client": str(uuid.uuid4())},
        ["en_cours"],
    ],
)
def test_corps_invalide_refuse(admin, commande_payee, corps):
    rep = _api(admin).post(
        f"{URL}{commande_payee.pk}/transition/", corps, format="json"
    )
    assert rep.status_code == 400
    commande_payee.refresh_from_db()
    assert commande_payee.etat == E.PAYEE


@pytest.mark.parametrize("methode", ["get", "put", "patch", "delete"])
def test_transition_post_uniquement(admin, commande_payee, methode):
    rep = getattr(_api(admin), methode)(f"{URL}{commande_payee.pk}/transition/")
    assert rep.status_code == 405


@pytest.mark.parametrize("methode", ["post", "put", "patch", "delete"])
def test_detail_admin_lecture_seule(admin, commande_payee, methode):
    rep = getattr(_api(admin), methode)(
        f"{URL}{commande_payee.pk}/", {"etat": E.CLOTUREE}, format="json"
    )
    assert rep.status_code == 405
    commande_payee.refresh_from_db()
    assert commande_payee.etat == E.PAYEE
