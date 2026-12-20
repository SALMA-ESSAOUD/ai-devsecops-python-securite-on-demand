"""Tests de sécurité du modèle Commande (EF-08, EF-09, EF-14 — P3).

Menaces couvertes (docs/threat-model/THREAT_MODEL.md) :
  T05 / T09 : falsification de l'état ou du montant d'une commande ;
  T11       : accès aux commandes d'un autre client (BOLA) ;
  T17       : prix imposé par le client au lieu du serveur ;
  A05       : injection / XSS stocké dans le périmètre déclaré ;
  rejeu et concurrence sur les transitions d'état (TOCTOU).
"""

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from apps.accounts.models import Role, User
from apps.audit.models import ActionType, AuditLog, Result
from apps.catalogue.models import Offre
from apps.missions.models import (
    PERIMETRE_MAX,
    Commande,
    EtatCommande,
    TransitionInterdite,
)
from tests.outils_mfa import avec_mfa

pytestmark = pytest.mark.django_db

E = EtatCommande


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def offre():
    return Offre.objects.create(
        slug="offre-test",
        intitule="Offre test",
        description="Description",
        prix_centimes=50_000,
        duree_jours=5,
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


def _creer(client, offre, valeur="exemple-fictif.com", type_="domaine"):
    return Commande.objects.creer(
        client=client, offre=offre, perimetre_type=type_, perimetre_valeur=valeur
    )


@pytest.fixture
def commande(client_a, offre):
    return _creer(client_a, offre)


@pytest.fixture
def commande_payee(commande):
    commande.marquer_payee()
    return commande


# ── Création et montant côté serveur (EF-14, T17) ─────────────────────────────


def test_creation_etat_initial_et_montant_copie_depuis_offre(commande, offre):
    assert commande.etat == E.EN_ATTENTE_PAIEMENT
    assert commande.montant_centimes == offre.prix_centimes
    assert commande.devise == offre.devise


def test_montant_relu_en_base_et_non_depuis_objet_fourni(client_a, offre):
    """Un objet Offre altéré en mémoire ne peut pas imposer son prix."""
    offre.prix_centimes = 1
    commande = _creer(client_a, offre)
    assert commande.montant_centimes == 50_000


def test_montant_fige_si_le_prix_de_l_offre_change(commande, offre):
    offre.prix_centimes = 99_000
    offre.save()
    commande.refresh_from_db()
    assert commande.montant_centimes == 50_000


def test_offre_inactive_refusee(client_a, offre):
    offre.active = False
    offre.save()
    with pytest.raises(ValidationError):
        _creer(client_a, offre)
    assert Commande.objects.count() == 0


def test_offre_desactivee_entre_lecture_et_commande_refusee(client_a, offre):
    """L'objet en mémoire dit « active », la base dit le contraire :
    la base fait foi."""
    Offre.objects.filter(pk=offre.pk).update(active=False)
    assert offre.active is True
    with pytest.raises(ValidationError):
        _creer(client_a, offre)


def test_utilisateur_anonyme_refuse(offre):
    with pytest.raises(PermissionDenied):
        _creer(AnonymousUser(), offre)


def test_compte_desactive_refuse(client_a, offre):
    client_a.is_active = False
    client_a.save()
    with pytest.raises(PermissionDenied):
        _creer(client_a, offre)


def test_creation_journalisee(commande, client_a):
    log = AuditLog.objects.get(action=ActionType.COMMANDE_CREEE)
    assert log.actor == client_a
    assert log.target_id == str(commande.pk)
    assert log.result == Result.SUCCES


def test_montant_nul_refuse_par_la_base(commande):
    with pytest.raises(IntegrityError), transaction.atomic():
        Commande.objects.filter(pk=commande.pk).update(montant_centimes=0)


def test_etat_inconnu_refuse_par_la_base(commande):
    with pytest.raises(IntegrityError), transaction.atomic():
        Commande.objects.filter(pk=commande.pk).update(etat="gratuite")


# ── Périmètre : liste blanche (A05) ───────────────────────────────────────────


@pytest.mark.parametrize(
    ("type_", "entree", "attendu"),
    [
        ("domaine", "Exemple-Fictif.COM", "exemple-fictif.com"),
        ("domaine", "app.client.exemple.org.", "app.client.exemple.org"),
        ("adresse_ip", "203.0.113.10", "203.0.113.10"),
        ("adresse_ip", "10.0.0.5", "10.0.0.5"),
        ("adresse_ip", "2001:db8:0:0::1", "2001:db8::1"),
    ],
)
def test_perimetre_valide_normalise(client_a, offre, type_, entree, attendu):
    commande = _creer(client_a, offre, valeur=entree, type_=type_)
    assert commande.perimetre_valeur == attendu


@pytest.mark.parametrize(
    ("type_", "entree"),
    [
        ("domaine", "<script>alert(1)</script>"),
        ("domaine", "exemple.com\n"),
        ("domaine", "exemple.com\nX-Injecte: 1"),
        ("domaine", "exemple.com' OR '1'='1"),
        ("domaine", "exemple.com; rm -rf /"),
        ("domaine", "http://exemple.com"),
        ("domaine", "exemple"),
        ("domaine", "-exemple.com"),
        ("domaine", "localhost"),
        ("domaine", "serveur.local"),
        ("domaine", "api.internal"),
        ("domaine", "ex" + chr(0x430) + "mple.com"),  # « a » cyrillique (homoglyphe)
        ("domaine", ""),
        ("domaine", "   "),
        ("domaine", ("a" * 60 + ".") * 5 + "com"),
        ("adresse_ip", "127.0.0.1"),
        ("adresse_ip", "0.0.0.0"),
        ("adresse_ip", "169.254.169.254"),  # métadonnées cloud
        ("adresse_ip", "224.0.0.1"),
        ("adresse_ip", "::1"),
        ("adresse_ip", "999.1.1.1"),
        ("adresse_ip", "exemple.com"),
        ("url", "exemple.com"),
    ],
)
def test_perimetre_invalide_refuse(client_a, offre, type_, entree):
    with pytest.raises(ValidationError):
        _creer(client_a, offre, valeur=entree, type_=type_)
    assert Commande.objects.count() == 0


def test_perimetre_trop_long_refuse(client_a, offre):
    with pytest.raises(ValidationError):
        _creer(client_a, offre, valeur="a" * (PERIMETRE_MAX + 1) + ".com")


# ── Immuabilité et protection de l'état (T05, T09) ────────────────────────────


@pytest.mark.parametrize(
    ("champ", "valeur"),
    [
        ("montant_centimes", 1),
        ("devise", "usd"),
        ("perimetre_valeur", "autre-cible.com"),
    ],
)
def test_champs_contractuels_immuables(commande, champ, valeur):
    setattr(commande, champ, valeur)
    with pytest.raises(ValidationError):
        commande.save()
    commande.refresh_from_db()
    assert getattr(commande, champ) != valeur


def test_client_immuable(commande, client_b):
    commande.client = client_b
    with pytest.raises(ValidationError):
        commande.save()


def test_etat_non_modifiable_par_save(commande):
    commande.etat = E.CLOTUREE
    with pytest.raises(ValidationError):
        commande.save()
    commande.refresh_from_db()
    assert commande.etat == E.EN_ATTENTE_PAIEMENT


def test_suppression_interdite(commande):
    with pytest.raises(PermissionDenied):
        commande.delete()
    with pytest.raises(PermissionDenied):
        Commande.objects.filter(pk=commande.pk).delete()
    assert Commande.objects.filter(pk=commande.pk).exists()


# ── Isolation par propriétaire (T11, API1 BOLA) ───────────────────────────────


def test_du_client_ne_renvoie_que_ses_commandes(client_a, client_b, offre):
    ca = _creer(client_a, offre)
    cb = _creer(client_b, offre)
    assert list(Commande.objects.du_client(client_a)) == [ca]
    assert list(Commande.objects.du_client(client_b)) == [cb]


def test_du_client_anonyme_ne_voit_rien(commande):
    assert not Commande.objects.du_client(AnonymousUser()).exists()
    assert not Commande.objects.du_client(None).exists()


# ── Paiement (transition réservée au webhook, EF-15/EF-16) ────────────────────


def test_marquer_payee(commande):
    commande.marquer_payee()
    commande.refresh_from_db()
    assert commande.etat == E.PAYEE
    assert commande.payee_le is not None


def test_rejeu_du_paiement_refuse(commande_payee):
    with pytest.raises(TransitionInterdite):
        commande_payee.marquer_payee()


def test_rejeu_avec_objet_perime_refuse(commande):
    """Deux traitements concurrents du même webhook : un seul aboutit."""
    copie = Commande.objects.get(pk=commande.pk)
    commande.marquer_payee()
    with pytest.raises(TransitionInterdite):
        copie.marquer_payee()


def test_admin_ne_peut_pas_marquer_payee(commande, admin):
    with pytest.raises(TransitionInterdite):
        commande.changer_etat(E.PAYEE, acteur=admin)
    commande.refresh_from_db()
    assert commande.etat == E.EN_ATTENTE_PAIEMENT


# ── Suivi de mission par l'administrateur (EF-09) ─────────────────────────────


def test_transitions_directes_par_admin(commande_payee, admin):
    commande_payee.changer_etat(E.EN_COURS, acteur=admin)
    commande_payee.refresh_from_db()
    assert commande_payee.etat == E.EN_COURS
    assert commande_payee.demarree_le is not None
    assert (
        AuditLog.objects.filter(
            action=ActionType.ETAT_MISSION, result=Result.SUCCES
        ).count()
        == 2  # paiement + démarrage
    )


def test_livraison_impossible_par_simple_transition(commande_payee, admin):
    """« Livrée » ne s'obtient que par le dépôt du rapport (EF-10)."""
    commande_payee.changer_etat(E.EN_COURS, acteur=admin)
    with pytest.raises(TransitionInterdite):
        commande_payee.changer_etat(E.LIVREE, acteur=admin)


def test_marquer_livree_sans_rapport_refuse(commande_payee, admin):
    commande_payee.changer_etat(E.EN_COURS, acteur=admin)
    with pytest.raises(TransitionInterdite):
        commande_payee.marquer_livree(acteur=admin)
    commande_payee.refresh_from_db()
    assert commande_payee.etat == E.EN_COURS


def test_marquer_livree_reserve_admin(commande_payee, admin, client_a):
    commande_payee.changer_etat(E.EN_COURS, acteur=admin)
    with pytest.raises(PermissionDenied):
        commande_payee.marquer_livree(acteur=client_a)


@pytest.mark.parametrize("cible", [E.LIVREE, E.CLOTUREE, E.EN_ATTENTE_PAIEMENT])
def test_saut_ou_retour_arriere_refuse(commande_payee, admin, cible):
    with pytest.raises(TransitionInterdite):
        commande_payee.changer_etat(cible, acteur=admin)
    commande_payee.refresh_from_db()
    assert commande_payee.etat == E.PAYEE


def test_transition_avant_paiement_refusee(commande, admin):
    with pytest.raises(TransitionInterdite):
        commande.changer_etat(E.EN_COURS, acteur=admin)


def test_client_ne_peut_pas_changer_l_etat(commande_payee, client_a):
    with pytest.raises(PermissionDenied):
        commande_payee.changer_etat(E.EN_COURS, acteur=client_a)
    commande_payee.refresh_from_db()
    assert commande_payee.etat == E.PAYEE
    refus = AuditLog.objects.get(action=ActionType.ETAT_MISSION, result=Result.ECHEC)
    assert refus.actor == client_a


def test_anonyme_ne_peut_pas_changer_l_etat(commande_payee):
    for acteur in (None, AnonymousUser()):
        with pytest.raises(PermissionDenied):
            commande_payee.changer_etat(E.EN_COURS, acteur=acteur)


def test_admin_desactive_refuse(commande_payee, admin):
    admin.is_active = False
    admin.save()
    with pytest.raises(PermissionDenied):
        commande_payee.changer_etat(E.EN_COURS, acteur=admin)


def test_transition_concurrente_refusee(commande_payee, admin):
    """Deux administrateurs agissent sur la même commande : un seul aboutit."""
    copie = Commande.objects.get(pk=commande_payee.pk)
    commande_payee.changer_etat(E.EN_COURS, acteur=admin)
    with pytest.raises(TransitionInterdite):
        copie.changer_etat(E.EN_COURS, acteur=admin)
