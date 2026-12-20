"""Tests de sécurité des rapports (EF-10, EF-11, ENF-S08 — P3).

Couvre : chiffrement AES-256-GCM et rotation de clés, validation des PDF,
dépôt réservé à l'administrateur, liens signés à usage unique et durée
limitée, isolation entre clients (CA-02, API1), intégrité SHA-256.
"""

import base64
import os
from datetime import timedelta
from pathlib import Path

import pytest
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Role, User
from apps.audit.models import ActionType, AuditLog, Result
from apps.catalogue.models import Offre
from apps.missions.models import Commande, EtatCommande
from apps.rapports import chiffrement
from apps.rapports.models import JetonTelechargement, Rapport
from apps.rapports.validation import valider_pdf
from tests.outils_mfa import avec_mfa

pytestmark = pytest.mark.django_db

E = EtatCommande
PDF_OK = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def _cle():
    return base64.urlsafe_b64encode(os.urandom(32)).decode()


@pytest.fixture(autouse=True)
def _environnement(settings, tmp_path):
    cache.clear()
    settings.RAPPORTS_STOCKAGE_DIR = str(tmp_path / "rapports")
    settings.RAPPORTS_CLES = f"v1:{_cle()}"
    settings.RAPPORTS_CLE_ACTIVE = "v1"
    yield
    cache.clear()


def _api(user=None):
    api = APIClient()
    if user is not None:
        api.credentials(
            HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}"
        )
    return api


def _pdf(contenu=PDF_OK, nom="rapport.pdf"):
    return SimpleUploadedFile(nom, contenu, content_type="application/pdf")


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


def _commande_en_cours(client, admin):
    commande = Commande.objects.creer(
        client=client,
        offre=Offre.objects.get(slug="test-intrusion"),
        perimetre_type="domaine",
        perimetre_valeur="cible.com",
    )
    commande.marquer_payee()
    commande.changer_etat(E.EN_COURS, acteur=admin)
    return commande


@pytest.fixture
def commande(client_a, admin):
    return _commande_en_cours(client_a, admin)


def _url_depot(commande):
    return f"/api/rapports/admin/commandes/{commande.pk}/"


def _deposer(admin, commande, fichier=None):
    return _api(admin).post(
        _url_depot(commande), {"fichier": fichier or _pdf()}, format="multipart"
    )


@pytest.fixture
def commande_livree(admin, commande):
    assert _deposer(admin, commande).status_code == 201
    commande.refresh_from_db()
    return commande


def _lien(user, commande):
    return _api(user).post(f"/api/rapports/commandes/{commande.pk}/lien/")


def _fichiers_stockes(settings):
    dossier = Path(settings.RAPPORTS_STOCKAGE_DIR)
    return list(dossier.iterdir()) if dossier.exists() else []


# ── Chiffrement (ENF-S08, A04) ────────────────────────────────────────────────


def test_chiffrement_aller_retour():
    c = chiffrement.chiffrer(PDF_OK, "r1")
    assert c.cle_version == "v1"
    assert PDF_OK not in c.donnees
    assert chiffrement.dechiffrer(c, "r1") == PDF_OK


def test_chiffrement_non_deterministe():
    """Nonce et clé de données aléatoires : jamais deux fois le même chiffré."""
    a = chiffrement.chiffrer(PDF_OK, "r1")
    b = chiffrement.chiffrer(PDF_OK, "r1")
    assert a.donnees != b.donnees
    assert a.cle_enveloppee != b.cle_enveloppee


def test_alteration_detectee():
    c = chiffrement.chiffrer(PDF_OK, "r1")
    altere = bytearray(c.donnees)
    altere[20] ^= 0x01
    with pytest.raises(chiffrement.ErreurChiffrement):
        chiffrement.dechiffrer(
            chiffrement.ContenuChiffre(bytes(altere), c.cle_enveloppee, "v1"), "r1"
        )


def test_fichier_echange_entre_rapports_detecte():
    """L'identifiant du rapport est lié au chiffré (AAD)."""
    c = chiffrement.chiffrer(PDF_OK, "r1")
    with pytest.raises(chiffrement.ErreurChiffrement):
        chiffrement.dechiffrer(c, "r2")


def test_donnees_tronquees_detectees():
    c = chiffrement.chiffrer(PDF_OK, "r1")
    with pytest.raises(chiffrement.ErreurChiffrement):
        chiffrement.dechiffrer(
            chiffrement.ContenuChiffre(c.donnees[:10], c.cle_enveloppee, "v1"), "r1"
        )


def test_rotation_de_cle(settings):
    ancienne = settings.RAPPORTS_CLES
    c1 = chiffrement.chiffrer(PDF_OK, "r1")
    settings.RAPPORTS_CLES = f"{ancienne},v2:{_cle()}"
    settings.RAPPORTS_CLE_ACTIVE = "v2"
    c2 = chiffrement.chiffrer(PDF_OK, "r2")
    assert c2.cle_version == "v2"
    assert chiffrement.dechiffrer(c1, "r1") == PDF_OK
    assert chiffrement.dechiffrer(c2, "r2") == PDF_OK


def test_cle_retiree_rend_le_rapport_illisible(settings):
    c1 = chiffrement.chiffrer(PDF_OK, "r1")
    settings.RAPPORTS_CLES = f"v2:{_cle()}"
    settings.RAPPORTS_CLE_ACTIVE = "v2"
    with pytest.raises(chiffrement.ErreurChiffrement):
        chiffrement.dechiffrer(c1, "r1")


@pytest.mark.parametrize(
    ("cles", "active"),
    [
        ("", ""),
        ("v1:" + base64.urlsafe_b64encode(b"court").decode(), "v1"),
        ("v1:!!pas-du-base64!!", "v1"),
        ("sans-separateur", "v1"),
        ("V 1:" + base64.urlsafe_b64encode(os.urandom(32)).decode(), "V 1"),
        ("v1:{k},v1:{k}", "v1"),
        ("v1:{k}", "v9"),
    ],
)
def test_configuration_invalide_echoue_ferme(settings, cles, active):
    settings.RAPPORTS_CLES = cles.replace("{k}", _cle())
    settings.RAPPORTS_CLE_ACTIVE = active
    with pytest.raises(ImproperlyConfigured):
        chiffrement.chiffrer(PDF_OK, "r1")


# ── Validation des PDF (A05, A08) ─────────────────────────────────────────────


def test_pdf_valide_accepte():
    assert valider_pdf(_pdf()) == PDF_OK


@pytest.mark.parametrize(
    ("contenu", "nom"),
    [
        (b"\x89PNG\r\n\x1a\n" + b"0" * 64, "image.pdf"),
        (b"<html><script>alert(1)</script>%PDF-1.4\n%%EOF", "polyglotte.pdf"),
        (b"MZ\x90\x00 executable", "programme.pdf"),
        (PDF_OK, "rapport.exe"),
        (PDF_OK, "rapport.pdf.html"),
        (b"%PDF-1.4\n1 0 obj<<>>endobj\n", "tronque.pdf"),
        (b"%PDF-9.9\n%%EOF", "version.pdf"),
        (PDF_OK.replace(b"/Catalog", b"/Catalog /OpenAction 2 0 R"), "a.pdf"),
        (PDF_OK.replace(b"/Catalog", b"/Catalog /JavaScript (x)"), "b.pdf"),
        (PDF_OK.replace(b"/Catalog", b"/Catalog /J#61vaScript (x)"), "c.pdf"),
        (PDF_OK.replace(b"/Catalog", b"/Catalog /JS (app.alert(1))"), "d.pdf"),
        (PDF_OK.replace(b"/Catalog", b"/Catalog /Launch << >>"), "e.pdf"),
        (PDF_OK.replace(b"/Catalog", b"/Catalog /EmbeddedFile 3 0 R"), "f.pdf"),
        (PDF_OK.replace(b"trailer\n<<>>", b"trailer\n<</Encrypt 4 0 R>>"), "g.pdf"),
    ],
)
def test_fichier_dangereux_refuse(contenu, nom):
    with pytest.raises(ValidationError):
        valider_pdf(_pdf(contenu, nom))


def test_fichier_vide_refuse():
    with pytest.raises(ValidationError):
        valider_pdf(_pdf(b""))


def test_fichier_trop_volumineux_refuse(settings):
    settings.RAPPORT_TAILLE_MAX = 32
    with pytest.raises(ValidationError):
        valider_pdf(_pdf())


# ── Dépôt par l'administrateur (EF-10) ────────────────────────────────────────


def test_depot_chiffre_et_livre_la_commande(settings, admin, commande):
    rep = _deposer(admin, commande)
    assert rep.status_code == 201
    assert rep.data["empreinte_sha256"] == chiffrement.empreinte_sha256(PDF_OK)
    assert not {"cle_enveloppee", "nom_stockage", "cle_version"} & set(rep.data)

    commande.refresh_from_db()
    assert commande.etat == E.LIVREE
    assert commande.livree_le is not None

    fichiers = _fichiers_stockes(settings)
    assert len(fichiers) == 1
    stocke = fichiers[0].read_bytes()
    assert b"%PDF" not in stocke and b"Catalog" not in stocke
    assert fichiers[0].name == f"{Rapport.objects.get().pk.hex}.enc"

    assert AuditLog.objects.filter(
        action=ActionType.RAPPORT_DEPOSE, result=Result.SUCCES, actor=admin
    ).exists()


def test_depot_refuse_si_mission_non_en_cours(settings, admin, client_a):
    commande = Commande.objects.creer(
        client=client_a,
        offre=Offre.objects.get(slug="audit-cloud"),
        perimetre_type="domaine",
        perimetre_valeur="cible.com",
    )
    commande.marquer_payee()
    assert _deposer(admin, commande).status_code == 409
    assert _fichiers_stockes(settings) == []  # aucun fichier orphelin
    commande.refresh_from_db()
    assert commande.etat == E.PAYEE
    assert AuditLog.objects.filter(
        action=ActionType.RAPPORT_DEPOSE, result=Result.ECHEC
    ).exists()


def test_second_depot_refuse(settings, admin, commande_livree):
    assert _deposer(admin, commande_livree).status_code == 409
    assert len(_fichiers_stockes(settings)) == 1


@pytest.mark.parametrize("acteur", ["anonyme", "client"])
def test_depot_reserve_admin(settings, client_a, commande, acteur):
    api = _api() if acteur == "anonyme" else _api(client_a)
    rep = api.post(_url_depot(commande), {"fichier": _pdf()}, format="multipart")
    assert rep.status_code == (401 if acteur == "anonyme" else 403)
    assert _fichiers_stockes(settings) == []


def test_depot_fichier_invalide(settings, admin, commande):
    rep = _deposer(admin, commande, _pdf(b"<script>alert(1)</script>", "x.pdf"))
    assert rep.status_code == 400
    assert _fichiers_stockes(settings) == []
    commande.refresh_from_db()
    assert commande.etat == E.EN_COURS


def test_depot_champs_supplementaires_refuses(admin, commande):
    rep = _api(admin).post(
        _url_depot(commande),
        {"fichier": _pdf(), "empreinte_sha256": "0" * 64},
        format="multipart",
    )
    assert rep.status_code == 400


def test_depot_plusieurs_fichiers_refuse(admin, commande):
    rep = _api(admin).post(
        _url_depot(commande),
        {"fichier": [_pdf(), _pdf(nom="b.pdf")]},
        format="multipart",
    )
    assert rep.status_code == 400


def test_depot_json_refuse(admin, commande):
    rep = _api(admin).post(_url_depot(commande), {"fichier": "x"}, format="json")
    assert rep.status_code == 415


def test_depot_commande_inconnue(admin):
    import uuid

    rep = _api(admin).post(
        f"/api/rapports/admin/commandes/{uuid.uuid4()}/",
        {"fichier": _pdf()},
        format="multipart",
    )
    assert rep.status_code == 404


def test_rapport_immuable_et_non_supprimable(commande_livree):
    from django.core.exceptions import PermissionDenied

    rapport = Rapport.objects.get()
    with pytest.raises(ValidationError):
        rapport.save()
    with pytest.raises(PermissionDenied):
        rapport.delete()
    with pytest.raises(PermissionDenied):
        Rapport.objects.all().delete()


def test_cloture_apres_livraison(admin, commande_livree):
    commande_livree.changer_etat(E.CLOTUREE, acteur=admin)
    commande_livree.refresh_from_db()
    assert commande_livree.etat == E.CLOTUREE


# ── Téléchargement par le client (EF-11, CA-02) ───────────────────────────────


def test_parcours_complet_de_telechargement(client_a, commande_livree):
    meta = _api(client_a).get(f"/api/rapports/commandes/{commande_livree.pk}/")
    assert meta.status_code == 200

    lien = _lien(client_a, commande_livree)
    assert lien.status_code == 201
    assert lien["Cache-Control"] == "no-store"

    rep = _api(client_a).get(lien.data["url"])
    assert rep.status_code == 200
    assert rep.content == PDF_OK
    assert rep["Content-Type"] == "application/pdf"
    assert rep["Content-Disposition"] == (
        f'attachment; filename="rapport-{commande_livree.pk}.pdf"'
    )
    assert rep["X-Content-Type-Options"] == "nosniff"
    assert "no-store" in rep["Cache-Control"]
    assert "sandbox" in rep["Content-Security-Policy"]
    assert AuditLog.objects.filter(
        action=ActionType.RAPPORT_TELECHARGE, result=Result.SUCCES, actor=client_a
    ).exists()


def test_jeton_stocke_uniquement_hache(client_a, commande_livree):
    jeton = _lien(client_a, commande_livree).data["url"].split("/")[-2]
    objet = JetonTelechargement.objects.get()
    assert objet.jeton_hash != jeton
    assert jeton not in objet.jeton_hash
    assert len(jeton) >= 43  # 256 bits


def test_lien_a_usage_unique(client_a, commande_livree):
    url = _lien(client_a, commande_livree).data["url"]
    api = _api(client_a)
    assert api.get(url).status_code == 200
    assert api.get(url).status_code == 404


def test_lien_expire(client_a, commande_livree):
    url = _lien(client_a, commande_livree).data["url"]
    JetonTelechargement.objects.update(expire_le=timezone.now() - timedelta(seconds=1))
    assert _api(client_a).get(url).status_code == 404


def test_lien_duree_limitee(settings, client_a, commande_livree):
    _lien(client_a, commande_livree)
    objet = JetonTelechargement.objects.get()
    duree = (objet.expire_le - objet.cree_le).total_seconds()
    assert duree <= settings.RAPPORT_LIEN_DUREE_SECONDES + 1


def test_lien_d_un_autre_client_inutilisable(client_a, client_b, commande_livree):
    """Un lien divulgué ne sert à rien sans le compte du propriétaire,
    et la tentative ne consomme pas le jeton du propriétaire."""
    url = _lien(client_a, commande_livree).data["url"]
    assert _api(client_b).get(url).status_code == 404
    assert _api(client_a).get(url).status_code == 200


def test_lien_sans_authentification_refuse(client_a, commande_livree):
    url = _lien(client_a, commande_livree).data["url"]
    assert _api().get(url).status_code == 401


def test_jeton_forge_refuse(client_a, commande_livree):
    faux = base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=")
    rep = _api(client_a).get(f"/api/rapports/telecharger/{faux}/")
    assert rep.status_code == 404
    assert AuditLog.objects.filter(
        action=ActionType.RAPPORT_TELECHARGE, result=Result.ECHEC
    ).exists()


@pytest.mark.parametrize("jeton", ["court", "../../etc/passwd", "a" * 200, "%00" * 10])
def test_jeton_mal_forme(client_a, jeton):
    assert _api(client_a).get(f"/api/rapports/telecharger/{jeton}/").status_code == 404


def test_rapport_d_un_autre_client_introuvable(client_b, commande_livree):
    pk = commande_livree.pk
    assert _api(client_b).get(f"/api/rapports/commandes/{pk}/").status_code == 404
    assert _lien(client_b, commande_livree).status_code == 404
    assert not JetonTelechargement.objects.exists()


def test_aucun_lien_avant_livraison(client_a, commande):
    assert _lien(client_a, commande).status_code == 404


def test_admin_ne_telecharge_pas_par_l_espace_client(admin, client_a, commande_livree):
    url = _lien(client_a, commande_livree).data["url"]
    assert _api(admin).get(url).status_code == 403


def test_telechargement_apres_cloture(admin, client_a, commande_livree):
    commande_livree.changer_etat(E.CLOTUREE, acteur=admin)
    url = _lien(client_a, commande_livree).data["url"]
    assert _api(client_a).get(url).status_code == 200


def test_fichier_altere_sur_disque_detecte(settings, client_a, commande_livree):
    fichier = _fichiers_stockes(settings)[0]
    donnees = bytearray(fichier.read_bytes())
    donnees[-1] ^= 0x01
    fichier.write_bytes(bytes(donnees))

    url = _lien(client_a, commande_livree).data["url"]
    rep = _api(client_a).get(url)
    assert rep.status_code == 500
    assert rep.data == {"detail": "Une erreur interne s'est produite."}
    assert AuditLog.objects.filter(
        action=ActionType.RAPPORT_TELECHARGE,
        result=Result.ECHEC,
        detail="contrôle d'intégrité échoué",
    ).exists()


def test_fichier_supprime_sur_disque_detecte(settings, client_a, commande_livree):
    _fichiers_stockes(settings)[0].unlink()
    url = _lien(client_a, commande_livree).data["url"]
    assert _api(client_a).get(url).status_code == 500


def test_limitation_des_liens(client_a, commande_livree):
    codes = [_lien(client_a, commande_livree).status_code for _ in range(31)]
    assert codes[:30] == [201] * 30
    assert codes[30] == 429
