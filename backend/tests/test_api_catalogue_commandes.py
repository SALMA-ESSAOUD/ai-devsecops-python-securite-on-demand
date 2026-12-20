"""Tests de sécurité de l'API catalogue et commandes (EF-07, EF-08, EF-12 — P3).

Couvre : CA-02 (isolation entre clients), ENF-S03 (refus par défaut),
OWASP API1 (BOLA), API3 (affectation massive), API5 (fonctions admin),
API6 (flux métier sensibles : quota et limitation de débit), EF-14.
"""

import uuid

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Role, User
from apps.audit.models import ActionType, AuditLog
from apps.catalogue.models import Offre
from apps.missions.models import MAX_COMMANDES_EN_ATTENTE, Commande, EtatCommande
from tests.outils_mfa import avec_mfa

pytestmark = pytest.mark.django_db

URL_OFFRES = "/api/catalogue/offres/"
URL_ADMIN_OFFRES = "/api/catalogue/admin/offres/"
URL_COMMANDES = "/api/commandes/"


@pytest.fixture(autouse=True)
def _vider_cache():
    # Les compteurs de limitation de débit sont stockés dans le cache.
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
def client_b():
    return User.objects.create_user(email="b@exemple.com", password="MotdepasseB1")


@pytest.fixture
def admin():
    return avec_mfa(User.objects.create_user(
        email="admin@exemple.com", password="AdminPass1", role=Role.ADMIN
    ))


@pytest.fixture
def offre():
    return Offre.objects.get(slug="test-intrusion")


@pytest.fixture
def offre_inactive():
    return Offre.objects.create(
        slug="offre-retiree",
        intitule="Offre retirée",
        description="Plus vendue",
        prix_centimes=10_000,
        duree_jours=3,
        active=False,
    )


def _corps(offre, **extra):
    corps = {
        "offre": str(offre.pk),
        "perimetre_type": "domaine",
        "perimetre_valeur": "exemple-fictif.com",
    }
    corps.update(extra)
    return corps


# ── Catalogue public ──────────────────────────────────────────────────────────


def test_catalogue_public_sans_authentification(offre_inactive):
    rep = _api().get(URL_OFFRES)
    assert rep.status_code == 200
    slugs = {o["slug"] for o in rep.data["results"]}
    assert "test-intrusion" in slugs
    assert "offre-retiree" not in slugs


def test_catalogue_public_n_expose_pas_les_champs_internes():
    rep = _api().get(URL_OFFRES)
    champs = set(rep.data["results"][0])
    assert champs == {
        "id",
        "slug",
        "intitule",
        "description",
        "prix_centimes",
        "devise",
        "duree_jours",
    }


def test_offre_inactive_introuvable_en_public(offre_inactive):
    assert _api().get(f"{URL_OFFRES}{offre_inactive.pk}/").status_code == 404


@pytest.mark.parametrize("methode", ["post", "put", "patch", "delete"])
def test_catalogue_public_lecture_seule(offre, methode):
    rep = getattr(_api(), methode)(f"{URL_OFFRES}{offre.pk}/", {}, format="json")
    assert rep.status_code in (401, 403, 405)


# ── Administration du catalogue (API5) ────────────────────────────────────────


def _nouvelle_offre(**extra):
    corps = {
        "slug": "nouvelle-offre",
        "intitule": "Nouvelle offre",
        "description": "Description",
        "prix_centimes": 75_000,
        "duree_jours": 7,
    }
    corps.update(extra)
    return corps


def test_admin_cree_une_offre_journalisee(admin):
    rep = _api(admin).post(URL_ADMIN_OFFRES, _nouvelle_offre(), format="json")
    assert rep.status_code == 201
    assert Offre.objects.filter(slug="nouvelle-offre").exists()
    assert AuditLog.objects.filter(
        action=ActionType.CATALOGUE_MODIFIE, actor=admin
    ).exists()


@pytest.mark.parametrize("acteur", ["anonyme", "client"])
def test_administration_catalogue_refusee_aux_non_admins(client_a, offre, acteur):
    api = _api() if acteur == "anonyme" else _api(client_a)
    attendu = {401} if acteur == "anonyme" else {403}
    assert api.get(URL_ADMIN_OFFRES).status_code in attendu
    assert (
        api.post(URL_ADMIN_OFFRES, _nouvelle_offre(), format="json").status_code
        in attendu
    )
    rep = api.patch(
        f"{URL_ADMIN_OFFRES}{offre.pk}/", {"prix_centimes": 100}, format="json"
    )
    assert rep.status_code in attendu
    offre.refresh_from_db()
    assert offre.prix_centimes == 2_700_000


def test_admin_desactive_une_offre_sans_la_supprimer(admin, offre):
    api = _api(admin)
    rep = api.patch(f"{URL_ADMIN_OFFRES}{offre.pk}/", {"active": False}, format="json")
    assert rep.status_code == 200
    assert api.delete(f"{URL_ADMIN_OFFRES}{offre.pk}/").status_code == 405
    assert (
        api.put(f"{URL_ADMIN_OFFRES}{offre.pk}/", {}, format="json").status_code == 405
    )
    assert Offre.objects.filter(pk=offre.pk, active=False).exists()


@pytest.mark.parametrize(
    "extra",
    [
        {"prix_centimes": 0},
        {"prix_centimes": -500},
        {"prix_centimes": 10_000_001},
        {"duree_jours": 0},
        {"devise": "btc"},
        {"intitule": "Offre\x00nulle"},
        {"intitule": "   "},
        {"id": str(uuid.uuid4())},
        {"champ_inconnu": "x"},
    ],
)
def test_admin_valeurs_invalides_refusees(admin, extra):
    rep = _api(admin).post(URL_ADMIN_OFFRES, _nouvelle_offre(**extra), format="json")
    assert rep.status_code == 400
    assert not Offre.objects.filter(slug="nouvelle-offre").exists()


def test_slug_non_modifiable(admin, offre):
    rep = _api(admin).patch(
        f"{URL_ADMIN_OFFRES}{offre.pk}/", {"slug": "autre"}, format="json"
    )
    assert rep.status_code == 400


# ── Création de commande (EF-08, EF-14, API3) ─────────────────────────────────


def test_client_cree_une_commande(client_a, offre):
    rep = _api(client_a).post(URL_COMMANDES, _corps(offre), format="json")
    assert rep.status_code == 201
    assert rep.data["montant_centimes"] == offre.prix_centimes
    assert rep.data["etat"] == EtatCommande.EN_ATTENTE_PAIEMENT
    commande = Commande.objects.get(pk=rep.data["id"])
    assert commande.client == client_a


@pytest.mark.parametrize(
    "champ_injecte",
    [
        {"montant_centimes": 1},
        {"prix_centimes": 1},
        {"devise": "usd"},
        {"etat": "payee"},
        {"client": "00000000-0000-0000-0000-000000000000"},
        {"id": "00000000-0000-0000-0000-000000000000"},
        {"payee_le": "2026-01-01T00:00:00Z"},
    ],
)
def test_affectation_massive_refusee(client_a, offre, champ_injecte):
    """API3 / T09 / T17 : tout champ hors offre et périmètre est rejeté."""
    rep = _api(client_a).post(
        URL_COMMANDES, _corps(offre, **champ_injecte), format="json"
    )
    assert rep.status_code == 400
    assert next(iter(champ_injecte)) in rep.data
    assert Commande.objects.count() == 0


def test_offre_inactive_ou_inconnue_meme_erreur(client_a, offre_inactive):
    api = _api(client_a)
    r1 = api.post(URL_COMMANDES, _corps(offre_inactive), format="json")
    corps = _corps(offre_inactive)
    corps["offre"] = str(uuid.uuid4())
    r2 = api.post(URL_COMMANDES, corps, format="json")
    assert r1.status_code == r2.status_code == 400
    assert r1.data["offre"][0].code == r2.data["offre"][0].code


@pytest.mark.parametrize(
    "valeur",
    ["<script>alert(1)</script>", "exemple.com\n", "exemple.com\r\nX: 1", "127.0.0.1"],
)
def test_perimetre_malveillant_refuse(client_a, offre, valeur):
    rep = _api(client_a).post(
        URL_COMMANDES, _corps(offre, perimetre_valeur=valeur), format="json"
    )
    assert rep.status_code == 400
    assert "perimetre_valeur" in rep.data


def test_corps_non_json_objet_refuse(client_a):
    rep = _api(client_a).post(URL_COMMANDES, ["liste"], format="json")
    assert rep.status_code == 400


def test_admin_ne_commande_pas(admin, offre):
    rep = _api(admin).post(URL_COMMANDES, _corps(offre), format="json")
    assert rep.status_code == 403


def test_anonyme_ne_commande_pas(offre):
    assert _api().post(URL_COMMANDES, _corps(offre), format="json").status_code == 401


def test_compte_desactive_refuse(client_a, offre):
    api = _api(client_a)
    client_a.is_active = False
    client_a.save()
    assert api.post(URL_COMMANDES, _corps(offre), format="json").status_code == 401


# ── Quota et limitation de débit (API6) ───────────────────────────────────────


def test_quota_commandes_en_attente(client_a, offre):
    api = _api(client_a)
    for _ in range(MAX_COMMANDES_EN_ATTENTE):
        assert api.post(URL_COMMANDES, _corps(offre), format="json").status_code == 201
    rep = api.post(URL_COMMANDES, _corps(offre), format="json")
    assert rep.status_code == 429
    assert Commande.objects.filter(client=client_a).count() == MAX_COMMANDES_EN_ATTENTE


def test_quota_libere_apres_paiement(client_a, offre):
    api = _api(client_a)
    for _ in range(MAX_COMMANDES_EN_ATTENTE):
        api.post(URL_COMMANDES, _corps(offre), format="json")
    Commande.objects.filter(client=client_a).first().marquer_payee()
    assert api.post(URL_COMMANDES, _corps(offre), format="json").status_code == 201


def test_quota_par_client(client_a, client_b, offre):
    for _ in range(MAX_COMMANDES_EN_ATTENTE):
        _api(client_a).post(URL_COMMANDES, _corps(offre), format="json")
    rep = _api(client_b).post(URL_COMMANDES, _corps(offre), format="json")
    assert rep.status_code == 201


def test_limitation_de_debit_creation(client_a, offre):
    """Même avec des requêtes invalides, le débit de POST est plafonné."""
    api = _api(client_a)
    codes = [
        api.post(URL_COMMANDES, {"offre": "x"}, format="json").status_code
        for _ in range(11)
    ]
    assert codes[:10] == [400] * 10
    assert codes[10] == 429


# ── Isolation entre clients (CA-02, API1 BOLA, T11) ───────────────────────────


@pytest.fixture
def commande_b(client_b, offre):
    return Commande.objects.creer(
        client=client_b,
        offre=offre,
        perimetre_type="domaine",
        perimetre_valeur="cible-b.com",
    )


def test_liste_ne_contient_que_ses_commandes(client_a, commande_b, offre):
    Commande.objects.creer(
        client=client_a,
        offre=offre,
        perimetre_type="domaine",
        perimetre_valeur="cible-a.com",
    )
    rep = _api(client_a).get(URL_COMMANDES)
    assert rep.status_code == 200
    ids = {c["id"] for c in rep.data["results"]}
    assert str(commande_b.pk) not in ids
    assert len(ids) == 1


def test_commande_d_un_autre_client_introuvable(client_a, commande_b):
    """404 et non 403 : on ne confirme pas l'existence de la commande."""
    rep = _api(client_a).get(f"{URL_COMMANDES}{commande_b.pk}/")
    assert rep.status_code == 404


def test_commande_inexistante_meme_reponse(client_a, commande_b):
    r_autre = _api(client_a).get(f"{URL_COMMANDES}{commande_b.pk}/")
    r_absente = _api(client_a).get(f"{URL_COMMANDES}{uuid.uuid4()}/")
    assert r_autre.status_code == r_absente.status_code == 404
    assert r_autre.data == r_absente.data


def test_proprietaire_voit_sa_commande(client_b, commande_b):
    rep = _api(client_b).get(f"{URL_COMMANDES}{commande_b.pk}/")
    assert rep.status_code == 200
    assert "client" not in rep.data


@pytest.mark.parametrize("methode", ["put", "patch", "delete"])
def test_commande_non_modifiable_par_api(client_b, commande_b, methode):
    rep = getattr(_api(client_b), methode)(
        f"{URL_COMMANDES}{commande_b.pk}/", {"etat": "cloturee"}, format="json"
    )
    assert rep.status_code == 405
    commande_b.refresh_from_db()
    assert commande_b.etat == EtatCommande.EN_ATTENTE_PAIEMENT


def test_identifiant_non_uuid_refuse(client_a):
    assert _api(client_a).get(f"{URL_COMMANDES}1/").status_code == 404
    assert _api(client_a).get(f"{URL_COMMANDES}' OR 1=1--/").status_code == 404
