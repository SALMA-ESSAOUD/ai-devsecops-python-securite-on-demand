"""Parcours complet et finitions du module P3.

1. Parcours de bout en bout, sans simulation de l'API P3 ni du webhook :
   commande → paiement Hyperswitch → webhook signé (vraie vérification HMAC)
   → mission en cours → dépôt du rapport → téléchargement client et admin.
2. Réponses 404 génériques : aucun nom de modèle interne, réponse identique
   pour un objet inexistant et pour l'objet d'un autre client.
3. Téléchargement du rapport par l'administrateur.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Role, User
from apps.audit.models import ActionType, AuditLog, Result
from apps.catalogue.models import Offre
from apps.missions.models import Commande, EtatCommande
from apps.payments.models import Recu
from tests.outils_mfa import avec_mfa

pytestmark = pytest.mark.django_db

E = EtatCommande
PDF_OK = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<<>>\n%%EOF\n"
URL_WEBHOOK = "/api/payments/webhook/"
CREER = "apps.payments.views.hyperswitch_client.creer_paiement"
LIRE = "apps.payments.services.hyperswitch_client.lire_paiement"


@pytest.fixture(autouse=True)
def _environnement(settings, tmp_path):
    cache.clear()
    settings.RAPPORTS_STOCKAGE_DIR = str(tmp_path / "rapports")
    settings.RAPPORTS_CLES = (
        "v1:" + base64.urlsafe_b64encode(os.urandom(32)).decode()
    )
    settings.RAPPORTS_CLE_ACTIVE = "v1"
    # Clé de webhook générée à chaque test : aucune valeur dans le code.
    settings.HYPERSWITCH_WEBHOOK_KEY = "cle-webhook-" + secrets.token_hex(24)
    yield
    cache.clear()


def _api(user=None):
    api = APIClient()
    if user is not None:
        api.credentials(
            HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}"
        )
    return api


def _signer(payload: bytes, cle: str) -> str:
    """En-tête X-Webhook-Signature-512 calculé comme Hyperswitch (HMAC-SHA512)."""
    return hmac.new(cle.encode(), payload, hashlib.sha512).hexdigest()


def _evenement_paiement(commande_id: str, payment_id: str = "pay_parcours") -> bytes:
    return json.dumps(
        {
            "merchant_id": "merchant_test",
            "event_id": f"evt_{secrets.token_hex(8)}",
            "event_type": "payment_succeeded",
            "content": {
                "type": "payment_details",
                "object": {
                    "payment_id": payment_id,
                    "status": "succeeded",
                    "metadata": {"commande_id": commande_id},
                },
            },
        }
    ).encode()


def _paiement_api(commande_id: str, montant: int, devise: str) -> dict:
    """Réponse de GET /payments/{id}, source de vérité du statut."""
    return {
        "payment_id": "pay_parcours",
        "status": "succeeded",
        "amount": montant,
        "currency": devise.upper(),
        "metadata": {"commande_id": commande_id},
    }


def _fichiers_stockes(settings):
    racine = Path(settings.RAPPORTS_STOCKAGE_DIR)
    return [f for f in racine.rglob("*") if f.is_file()]


def _webhook(payload: bytes, signature: str):
    return APIClient().post(
        URL_WEBHOOK,
        data=payload,
        content_type="application/json",
        HTTP_X_WEBHOOK_SIGNATURE_512=signature,
    )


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


# ── 1. Parcours complet ──────────────────────────────────────────────────────


def test_parcours_commander_payer_livrer_telecharger(settings, client_a, admin, offre):
    api_client, api_admin = _api(client_a), _api(admin)

    # Commande : le client n'envoie ni prix ni état.
    rep = api_client.post(
        "/api/commandes/",
        {"offre": str(offre.pk), "perimetre_type": "domaine",
         "perimetre_valeur": "cible-fictive.com"},
        format="json",
    )
    assert rep.status_code == 201, rep.data
    commande_id = rep.data["id"]
    assert rep.data["etat"] == E.EN_ATTENTE_PAIEMENT
    assert rep.data["montant_centimes"] == offre.prix_centimes

    # Paiement Hyperswitch (seuls appels réseau, simulés).
    cree = {"payment_id": "pay_parcours", "client_secret": "pay_parcours_secret"}
    with patch(CREER, return_value=cree) as creer:
        rep = api_client.post(
            "/api/payments/create-payment-intent/",
            {"commande_id": commande_id}, format="json",
        )
    assert rep.status_code == 201
    assert creer.call_args.kwargs["montant_centimes"] == offre.prix_centimes

    # Webhook falsifié : refusé, la commande reste impayée.
    payload = _evenement_paiement(commande_id)
    assert _webhook(payload, _signer(payload, "z" * 48)).status_code == 400
    assert Commande.objects.get(pk=commande_id).etat == E.EN_ATTENTE_PAIEMENT

    # Webhook signé, confirmé par l'API : commande payée, reçu émis ;
    # un rejeu ne fait rien.
    paiement = _paiement_api(commande_id, offre.prix_centimes, offre.devise)
    signature = _signer(payload, settings.HYPERSWITCH_WEBHOOK_KEY)
    with patch(LIRE, return_value=paiement):
        assert _webhook(payload, signature).status_code == 200
        assert Commande.objects.get(pk=commande_id).etat == E.PAYEE
        assert Recu.objects.filter(commande_id=commande_id).count() == 1
        rep = _webhook(payload, signature)
    assert rep.data == {"status": "already_processed"}
    assert Recu.objects.filter(commande_id=commande_id).count() == 1

    # Mission démarrée puis rapport déposé par l'administrateur.
    rep = api_admin.post(
        f"/api/commandes/admin/{commande_id}/transition/", {"etat": E.EN_COURS},
        format="json",
    )
    assert rep.status_code == 200
    rep = api_admin.post(
        f"/api/rapports/admin/commandes/{commande_id}/",
        {"fichier": SimpleUploadedFile("rapport.pdf", PDF_OK, "application/pdf")},
        format="multipart",
    )
    assert rep.status_code == 201
    assert Commande.objects.get(pk=commande_id).etat == E.LIVREE

    # Stockage chiffré : le PDF n'apparaît pas en clair sur le disque.
    stockes = _fichiers_stockes(settings)
    assert stockes and all(PDF_OK not in p.read_bytes() for p in stockes)

    # Téléchargement client : lien à usage unique.
    lien = api_client.post(f"/api/rapports/commandes/{commande_id}/lien/").data["url"]
    rep = api_client.get(lien)
    assert rep.status_code == 200
    assert rep.content == PDF_OK
    assert api_client.get(lien).status_code == 404

    # Téléchargement administrateur : même contenu.
    rep = api_admin.get(f"/api/rapports/admin/commandes/{commande_id}/fichier/")
    assert rep.status_code == 200
    assert rep.content == PDF_OK


# ── 2. 404 génériques ────────────────────────────────────────────────────────


def _commande(client, offre):
    return Commande.objects.creer(
        client=client, offre=offre, perimetre_type="domaine",
        perimetre_valeur="cible.com",
    )


def _assert_404_generique(rep):
    assert rep.status_code == 404
    texte = json.dumps(rep.data)
    for nom in ("Commande", "Offre", "Rapport", "matches"):
        assert nom not in texte, texte


def test_detail_commande_autrui_et_inexistante_identiques(client_a, client_b, offre):
    commande = _commande(client_a, offre)
    autrui = _api(client_b).get(f"/api/commandes/{commande.pk}/")
    inexistante = _api(client_b).get(f"/api/commandes/{uuid.uuid4()}/")
    _assert_404_generique(autrui)
    _assert_404_generique(inexistante)
    assert autrui.data == inexistante.data


def test_offre_publique_inexistante(offre):
    _assert_404_generique(APIClient().get(f"/api/catalogue/offres/{uuid.uuid4()}/"))


def test_routes_admin_404_generiques(admin):
    api, inconnu = _api(admin), uuid.uuid4()
    _assert_404_generique(api.get(f"/api/catalogue/admin/offres/{inconnu}/"))
    _assert_404_generique(api.get(f"/api/commandes/admin/{inconnu}/"))
    _assert_404_generique(
        api.post(f"/api/commandes/admin/{inconnu}/transition/",
                 {"etat": E.EN_COURS}, format="json")
    )
    _assert_404_generique(api.get(f"/api/rapports/admin/commandes/{inconnu}/"))
    _assert_404_generique(api.get(f"/api/rapports/admin/commandes/{inconnu}/fichier/"))


def test_rapport_client_404_generique(client_a, client_b, offre):
    commande = _commande(client_a, offre)
    _assert_404_generique(_api(client_b).get(f"/api/rapports/commandes/{commande.pk}/"))


# ── 3. Téléchargement administrateur ─────────────────────────────────────────


@pytest.fixture
def commande_livree(client_a, admin, offre):
    commande = _commande(client_a, offre)
    commande.marquer_payee()
    commande.changer_etat(E.EN_COURS, acteur=admin)
    rep = _api(admin).post(
        f"/api/rapports/admin/commandes/{commande.pk}/",
        {"fichier": SimpleUploadedFile("audit.pdf", PDF_OK, "application/pdf")},
        format="multipart",
    )
    assert rep.status_code == 201
    return commande


def _url_admin(commande):
    return f"/api/rapports/admin/commandes/{commande.pk}/fichier/"


def test_admin_telecharge_avec_entetes_et_audit(admin, commande_livree):
    rep = _api(admin).get(_url_admin(commande_livree))
    assert rep.status_code == 200
    assert rep.content == PDF_OK
    assert rep["Content-Type"] == "application/pdf"
    assert rep["Content-Disposition"].startswith("attachment;")
    assert rep["Cache-Control"] == "no-store, private"
    assert rep["Content-Security-Policy"] == "default-src 'none'; sandbox"
    assert AuditLog.objects.filter(
        action=ActionType.RAPPORT_TELECHARGE, result=Result.SUCCES,
        detail="administrateur", actor=admin,
    ).exists()


@pytest.mark.parametrize("qui", ["anonyme", "proprietaire", "autre_client"])
def test_telechargement_admin_refuse_aux_non_admins(
    qui, client_a, client_b, commande_livree
):
    user = {"anonyme": None, "proprietaire": client_a, "autre_client": client_b}[qui]
    rep = _api(user).get(_url_admin(commande_livree))
    assert rep.status_code in (401, 403)
    assert rep.get("Content-Type") != "application/pdf"


def test_telechargement_admin_avant_depot(admin, client_a, offre):
    _assert_404_generique(_api(admin).get(_url_admin(_commande(client_a, offre))))


def test_telechargement_admin_fichier_altere(settings, admin, commande_livree):
    fichier = _fichiers_stockes(settings)[0]
    donnees = bytearray(fichier.read_bytes())
    donnees[-1] ^= 0x01
    fichier.write_bytes(bytes(donnees))
    rep = _api(admin).get(_url_admin(commande_livree))
    assert rep.status_code == 500
    assert rep.data == {"detail": "Une erreur interne s'est produite."}
    assert AuditLog.objects.filter(
        action=ActionType.RAPPORT_TELECHARGE, result=Result.ECHEC,
        detail="contrôle d'intégrité échoué",
    ).exists()


def test_webhook_signe_avec_montant_falsifie_refuse(settings, client_a, offre):
    """Un événement signé dont le montant ne correspond pas laisse la
    commande impayée (défense en profondeur, revue de sécurité P2)."""
    rep = _api(client_a).post(
        "/api/commandes/",
        {"offre": str(offre.pk), "perimetre_type": "domaine",
         "perimetre_valeur": "cible-fictive.com"},
        format="json",
    )
    commande_id = rep.data["id"]
    payload = _evenement_paiement(commande_id)
    paiement = _paiement_api(commande_id, 1, offre.devise)
    with patch(LIRE, return_value=paiement):
        rep = _webhook(payload, _signer(payload, settings.HYPERSWITCH_WEBHOOK_KEY))
    assert rep.status_code == 200
    assert Commande.objects.get(pk=commande_id).etat == E.EN_ATTENTE_PAIEMENT
    assert not Recu.objects.filter(commande_id=commande_id).exists()
