"""
Tests de sécurité transverses — autorisation sur les ressources métier
(Tier 1 T1-03, P1).

Complète ``test_securite_autorisation.py`` (comptes, audit, MFA) avec les
ressources livrées par P2 et P3 : commandes, rapports, reçus, paiements et
fonctions d'administration. Chaque module a déjà ses propres tests ; ce
fichier vérifie la même règle sur toute l'API, d'un seul endroit.

Exigences couvertes :
  CA-02   : un client n'accède à aucune commande, rapport ni reçu d'un autre
            client ;
  ENF-S03 : refus par défaut, contrôle par objet et par fonction ;
  T11     : BOLA / IDOR (OWASP API1) ;
  API5    : fonctions d'administration réservées à l'administrateur ;
  T11     : la ressource d'un autre client répond exactement comme une
            ressource inexistante (pas d'énumération).
"""

import base64
import os
import uuid

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Role, User
from apps.catalogue.models import Offre
from apps.missions.models import Commande, EtatCommande
from apps.payments.models import Recu
from tests.outils_mfa import avec_mfa

pytestmark = pytest.mark.django_db

PDF_OK = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<<>>\n%%EOF\n"
INCONNU = "00000000-0000-4000-8000-000000000000"


# ── Environnement et utilisateurs ─────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _environnement(settings, tmp_path):
    # Les throttles (liens, création de commandes) utilisent le cache.
    cache.clear()
    cle = base64.urlsafe_b64encode(os.urandom(32)).decode()
    settings.RAPPORTS_STOCKAGE_DIR = str(tmp_path / "rapports")
    settings.RAPPORTS_CLES = f"v1:{cle}"
    settings.RAPPORTS_CLE_ACTIVE = "v1"
    yield
    cache.clear()


def _api(user=None):
    api = APIClient()
    if user is not None:
        jeton = RefreshToken.for_user(user).access_token
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {jeton}")
    return api


@pytest.fixture
def client_a():
    return User.objects.create_user(email="bola_a@exemple.com", password="MotdepasseA1")


@pytest.fixture
def client_b():
    return User.objects.create_user(email="bola_b@exemple.com", password="MotdepasseB1")


@pytest.fixture
def admin():
    return avec_mfa(User.objects.create_user(
        email="bola_admin@exemple.com", password="AdminPass1", role=Role.ADMIN
    ))


@pytest.fixture
def offre():
    return Offre.objects.get(slug="test-intrusion")


def _creer_commande(client, offre):
    return Commande.objects.creer(
        client=client,
        offre=offre,
        perimetre_type="domaine",
        perimetre_valeur="cible-fictive.com",
    )


@pytest.fixture
def commande_b_attente(client_b, offre):
    """Commande de B, pas encore payée."""
    return _creer_commande(client_b, offre)


@pytest.fixture
def commande_b_livree(client_b, admin, offre):
    """Commande de B payée, livrée avec rapport, et son reçu."""
    commande = _creer_commande(client_b, offre)
    commande.marquer_payee()
    commande.changer_etat(EtatCommande.EN_COURS, acteur=admin)
    fichier = SimpleUploadedFile("r.pdf", PDF_OK, content_type="application/pdf")
    rep = _api(admin).post(
        f"/api/rapports/admin/commandes/{commande.pk}/",
        {"fichier": fichier},
        format="multipart",
    )
    assert rep.status_code == 201, rep.content
    commande.refresh_from_db()
    assert commande.etat == EtatCommande.LIVREE
    Recu.objects.create(
        commande=commande,
        user=client_b,
        montant_centimes=commande.montant_centimes,
        devise=commande.devise,
        reference_paiement="pay_test_bola",
    )
    return commande


def _recu(commande):
    return Recu.objects.get(commande=commande)


# ── 1. BOLA : le client A face aux ressources du client B ────────────────────


def test_proprietaire_accede_a_ses_ressources(client_b, commande_b_livree):
    """Contrôle positif : sans lui, un 404 partout pourrait cacher un bug."""
    api = _api(client_b)
    pk = commande_b_livree.pk
    assert api.get(f"/api/commandes/{pk}/").status_code == 200
    assert api.get(f"/api/rapports/commandes/{pk}/").status_code == 200
    assert api.post(f"/api/rapports/commandes/{pk}/lien/").status_code == 201
    recu_id = _recu(commande_b_livree).id
    assert api.get(f"/api/payments/recus/{recu_id}/").status_code == 200


def test_commande_d_un_autre_client_introuvable(client_a, commande_b_livree):
    rep = _api(client_a).get(f"/api/commandes/{commande_b_livree.pk}/")
    assert rep.status_code == 404


def test_rapport_d_un_autre_client_introuvable(client_a, commande_b_livree):
    api = _api(client_a)
    pk = commande_b_livree.pk
    assert api.get(f"/api/rapports/commandes/{pk}/").status_code == 404
    assert api.post(f"/api/rapports/commandes/{pk}/lien/").status_code == 404


def test_recu_d_un_autre_client_introuvable(client_a, commande_b_livree):
    recu_id = _recu(commande_b_livree).id
    rep = _api(client_a).get(f"/api/payments/recus/{recu_id}/")
    assert rep.status_code == 404


def test_paiement_de_la_commande_d_un_autre_client_refuse(
    client_a, commande_b_attente
):
    """A ne peut pas créer un paiement pour la commande de B.

    Le refus a lieu avant tout appel à Hyperswitch (get_object_or_404 filtré
    par propriétaire)."""
    rep = _api(client_a).post(
        "/api/payments/create-payment-intent/",
        {"commande_id": str(commande_b_attente.pk)},
        format="json",
    )
    assert rep.status_code == 404


def test_listes_ne_contiennent_que_ses_propres_ressources(
    client_a, client_b, offre, commande_b_livree
):
    commande_a = _creer_commande(client_a, offre)
    api = _api(client_a)

    commandes = api.get("/api/commandes/").json()
    ids = {c["id"] for c in commandes.get("results", commandes)}
    assert ids == {str(commande_a.pk)}

    recus = api.get("/api/payments/recus/").json()
    assert recus.get("results", recus) == []


# ── 2. Non-divulgation : autre client == ressource inexistante ───────────────


@pytest.mark.parametrize(
    ("methode", "gabarit"),
    [
        ("get", "/api/commandes/{}/"),
        ("get", "/api/rapports/commandes/{}/"),
        ("post", "/api/rapports/commandes/{}/lien/"),
    ],
)
def test_reponse_identique_a_une_ressource_inexistante(
    client_a, commande_b_livree, methode, gabarit
):
    api = _api(client_a)
    rep_autre = getattr(api, methode)(gabarit.format(commande_b_livree.pk))
    cache.clear()  # le lien est limité en débit : même budget pour les deux
    rep_inconnu = getattr(api, methode)(gabarit.format(INCONNU))
    assert rep_autre.status_code == rep_inconnu.status_code == 404
    assert rep_autre.content == rep_inconnu.content


def test_recu_reponse_identique_a_un_recu_inexistant(client_a, commande_b_livree):
    api = _api(client_a)
    rep_autre = api.get(f"/api/payments/recus/{_recu(commande_b_livree).id}/")
    rep_inconnu = api.get(f"/api/payments/recus/{uuid.uuid4()}/")
    assert rep_autre.status_code == rep_inconnu.status_code == 404
    assert rep_autre.content == rep_inconnu.content


# ── 3. Fonctions d'administration (API5) ─────────────────────────────────────


def _requetes_admin(pk):
    return [
        ("get", "/api/commandes/admin/", None),
        ("get", f"/api/commandes/admin/{pk}/", None),
        ("post", f"/api/commandes/admin/{pk}/transition/", {"etat": "cloturee"}),
        ("get", f"/api/rapports/admin/commandes/{pk}/", None),
        ("get", "/api/catalogue/admin/offres/", None),
        ("post", "/api/catalogue/admin/offres/", {"slug": "pirate"}),
        ("get", "/api/audit/", None),
        ("get", "/api/audit/dashboard/", None),
    ]


def test_client_refuse_sur_toutes_les_fonctions_admin(client_a, commande_b_livree):
    api = _api(client_a)
    for methode, url, corps in _requetes_admin(commande_b_livree.pk):
        rep = getattr(api, methode)(url, corps, format="json")
        assert rep.status_code == 403, f"{methode.upper()} {url} -> {rep.status_code}"


def test_client_proprietaire_refuse_aussi_sur_les_fonctions_admin(
    client_b, commande_b_livree
):
    """Être propriétaire de la commande ne donne aucun droit d'administration
    (pas de clôture de sa propre mission, pas de dépôt de rapport)."""
    api = _api(client_b)
    pk = commande_b_livree.pk
    rep = api.post(
        f"/api/commandes/admin/{pk}/transition/", {"etat": "cloturee"}, format="json"
    )
    assert rep.status_code == 403
    fichier = SimpleUploadedFile("x.pdf", PDF_OK, content_type="application/pdf")
    rep = api.post(
        f"/api/rapports/admin/commandes/{pk}/",
        {"fichier": fichier},
        format="multipart",
    )
    assert rep.status_code == 403
    commande_b_livree.refresh_from_db()
    assert commande_b_livree.etat == EtatCommande.LIVREE


def test_admin_accede_aux_fonctions_admin(admin, commande_b_livree):
    """Contrôle positif : les mêmes requêtes en lecture passent pour l'admin."""
    api = _api(admin)
    for methode, url, _corps in _requetes_admin(commande_b_livree.pk):
        if methode == "get":
            rep = api.get(url)
            assert rep.status_code == 200, f"GET {url} -> {rep.status_code}"


# ── 4. Séparation des rôles : l'admin n'utilise pas l'espace client ─────────


def test_admin_refuse_sur_l_espace_client(admin, commande_b_livree):
    api = _api(admin)
    pk = commande_b_livree.pk
    assert api.get("/api/commandes/").status_code == 403
    assert api.get(f"/api/commandes/{pk}/").status_code == 403
    assert api.post(f"/api/rapports/commandes/{pk}/lien/").status_code == 403


def test_admin_ne_peut_pas_payer_la_commande_d_un_client(admin, commande_b_attente):
    rep = _api(admin).post(
        "/api/payments/create-payment-intent/",
        {"commande_id": str(commande_b_attente.pk)},
        format="json",
    )
    assert rep.status_code == 404


def test_admin_ne_voit_pas_les_recus_des_clients(admin, commande_b_livree):
    api = _api(admin)
    recus = api.get("/api/payments/recus/").json()
    assert recus.get("results", recus) == []
    rep = api.get(f"/api/payments/recus/{_recu(commande_b_livree).id}/")
    assert rep.status_code == 404


# ── 5. Refus par défaut : aucun accès anonyme aux ressources métier ─────────


@pytest.mark.parametrize(
    ("methode", "url"),
    [
        ("get", "/api/commandes/"),
        ("post", "/api/commandes/"),
        ("get", f"/api/commandes/{INCONNU}/"),
        ("get", "/api/commandes/admin/"),
        ("post", f"/api/commandes/admin/{INCONNU}/transition/"),
        ("get", f"/api/rapports/commandes/{INCONNU}/"),
        ("post", f"/api/rapports/commandes/{INCONNU}/lien/"),
        ("get", f"/api/rapports/admin/commandes/{INCONNU}/"),
        ("get", "/api/catalogue/admin/offres/"),
        ("post", "/api/payments/create-payment-intent/"),
        ("get", "/api/payments/recus/"),
        ("get", f"/api/payments/recus/{INCONNU}/"),
    ],
)
def test_anonyme_refuse(methode, url):
    rep = getattr(APIClient(), methode)(url, {}, format="json")
    assert rep.status_code == 401, f"{methode.upper()} {url} -> {rep.status_code}"


# ── 6. Affectation massive : impossible de commander pour un autre ──────────


@pytest.mark.parametrize(
    ("champ", "valeur"),
    [("client", "B"), ("montant_centimes", 1), ("etat", "payee")],
)
def test_champs_proteges_refuses_a_la_creation(
    client_a, client_b, offre, champ, valeur
):
    """Un champ hors contrat (propriétaire, montant, état) est refusé en 400 :
    il n'est ni ignoré silencieusement ni appliqué."""
    corps = {
        "offre": str(offre.pk),
        "perimetre_type": "domaine",
        "perimetre_valeur": "cible-fictive.com",
        champ: str(client_b.pk) if valeur == "B" else valeur,
    }
    rep = _api(client_a).post("/api/commandes/", corps, format="json")
    assert rep.status_code == 400
    assert champ in rep.json()
    assert not Commande.objects.exists()


def test_commande_creee_pour_soi_au_prix_serveur(client_a, client_b, offre):
    rep = _api(client_a).post(
        "/api/commandes/",
        {
            "offre": str(offre.pk),
            "perimetre_type": "domaine",
            "perimetre_valeur": "cible-fictive.com",
        },
        format="json",
    )
    assert rep.status_code == 201, rep.content
    commande = Commande.objects.get(pk=rep.json()["id"])
    assert commande.client_id == client_a.pk
    assert commande.montant_centimes == offre.prix_centimes
    assert commande.etat == EtatCommande.EN_ATTENTE_PAIEMENT
    assert not Commande.objects.du_client(client_b).exists()
