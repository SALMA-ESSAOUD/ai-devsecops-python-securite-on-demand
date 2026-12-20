"""Tests de la rotation de la clé maître des rapports (ENF-S08, ENF-S09 — P3).

Vérifie que la commande rotation_cles_rapports ré-enveloppe les clés sans
réécrire les fichiers, qu'elle ne touche jamais un rapport altéré, qu'elle
est idempotente et qu'elle échoue fermée si la configuration est invalide.
"""

import base64
import os
from io import StringIO
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.accounts.models import Role, User
from apps.catalogue.models import Offre
from apps.missions.models import Commande, EtatCommande
from apps.rapports.models import Rapport
from apps.rapports.services import deposer_rapport, lire_rapport
from tests.outils_mfa import avec_mfa

pytestmark = pytest.mark.django_db

PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<<>>\n%%EOF\n"
V1 = base64.urlsafe_b64encode(os.urandom(32)).decode()
V2 = base64.urlsafe_b64encode(os.urandom(32)).decode()


@pytest.fixture(autouse=True)
def _cle_v1(settings, tmp_path):
    settings.RAPPORTS_STOCKAGE_DIR = str(tmp_path / "rapports")
    settings.RAPPORTS_CLES = f"v1:{V1}"
    settings.RAPPORTS_CLE_ACTIVE = "v1"


@pytest.fixture
def admin():
    return avec_mfa(User.objects.create_user(
        email="admin@exemple.com", password="AdminPass1", role=Role.ADMIN
    ))


def _rapport(admin, n=0):
    client = User.objects.create_user(
        email=f"client{n}@exemple.com", password="MotdepasseA1"
    )
    commande = Commande.objects.creer(
        client=client,
        offre=Offre.objects.get(slug="test-intrusion"),
        perimetre_type="domaine",
        perimetre_valeur="cible.com",
    )
    commande.marquer_payee()
    commande.changer_etat(EtatCommande.EN_COURS, acteur=admin)
    fichier = SimpleUploadedFile("r.pdf", PDF, content_type="application/pdf")
    return deposer_rapport(commande_id=commande.pk, fichier=fichier, acteur=admin)


def _fichier(settings, rapport) -> Path:
    return Path(settings.RAPPORTS_STOCKAGE_DIR) / rapport.nom_stockage


def _activer_v2(settings, garder_v1=True):
    settings.RAPPORTS_CLES = f"v1:{V1},v2:{V2}" if garder_v1 else f"v2:{V2}"
    settings.RAPPORTS_CLE_ACTIVE = "v2"


def _rotation(*args):
    sortie = StringIO()
    call_command("rotation_cles_rapports", *args, stdout=sortie, stderr=StringIO())
    return sortie.getvalue()


def test_rotation_reenveloppe_sans_reecrire_le_fichier(settings, admin):
    rapport = _rapport(admin)
    chiffre_avant = _fichier(settings, rapport).read_bytes()
    enveloppe_avant = bytes(rapport.cle_enveloppee)
    _activer_v2(settings)

    sortie = _rotation()

    rapport.refresh_from_db()
    assert "ré-enveloppés : 1" in sortie
    assert rapport.cle_version == "v2"
    assert bytes(rapport.cle_enveloppee) != enveloppe_avant
    # Même DEK : le fichier chiffré est strictement identique.
    assert _fichier(settings, rapport).read_bytes() == chiffre_avant
    assert lire_rapport(rapport) == PDF


def test_ancienne_cle_retirable_apres_rotation(settings, admin):
    rapport = _rapport(admin)
    _activer_v2(settings)
    _rotation()
    _activer_v2(settings, garder_v1=False)  # v1 retirée de l'environnement
    rapport.refresh_from_db()
    assert lire_rapport(rapport) == PDF


def test_simulation_ne_modifie_rien(settings, admin):
    rapport = _rapport(admin)
    _activer_v2(settings)
    sortie = _rotation("--simulation")
    rapport.refresh_from_db()
    assert "simulation" in sortie
    assert rapport.cle_version == "v1"


def test_rotation_idempotente(settings, admin):
    _rapport(admin, 1)
    _rapport(admin, 2)
    _activer_v2(settings)
    assert "ré-enveloppés : 2" in _rotation()
    assert "Rapports à traiter : 0" in _rotation()
    assert set(Rapport.objects.values_list("cle_version", flat=True)) == {"v2"}


def test_rapport_altere_jamais_reenveloppe(settings, admin):
    sain = _rapport(admin, 1)
    altere = _rapport(admin, 2)
    chemin = _fichier(settings, altere)
    donnees = bytearray(chemin.read_bytes())
    donnees[-1] ^= 0x01
    chemin.write_bytes(bytes(donnees))
    _activer_v2(settings)

    with pytest.raises(CommandError, match="Rotation incomplète"):
        _rotation()

    sain.refresh_from_db()
    altere.refresh_from_db()
    assert sain.cle_version == "v2"
    assert altere.cle_version == "v1"  # inchangé : enquête avant tout retrait


def test_version_absente_signalee(settings, admin):
    rapport = _rapport(admin)
    _activer_v2(settings, garder_v1=False)  # v1 retirée trop tôt
    with pytest.raises(CommandError, match="Rotation incomplète"):
        _rotation()
    rapport.refresh_from_db()
    assert rapport.cle_version == "v1"


@pytest.mark.parametrize(
    ("cles", "active"),
    [("", ""), (f"v1:{V1}", "v9"), ("v1:pas-une-cle", "v1")],
)
def test_configuration_invalide_echoue_ferme(settings, admin, cles, active):
    rapport = _rapport(admin)
    settings.RAPPORTS_CLES = cles
    settings.RAPPORTS_CLE_ACTIVE = active
    with pytest.raises(CommandError, match="Configuration des clés invalide"):
        _rotation()
    rapport.refresh_from_db()
    assert rapport.cle_version == "v1"
