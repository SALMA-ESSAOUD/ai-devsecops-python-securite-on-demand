"""Tests du modèle Offre (EF-07, EF-12, EF-14 — P3).

Vérifie que les règles de prix et de durée tiennent aussi en base
(CheckConstraint), pas seulement dans les validateurs Django.
"""
import uuid

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.accounts.models import User
from apps.catalogue.models import Offre
from apps.missions.models import Commande

pytestmark = pytest.mark.django_db


def _offre(**kwargs):
    valeurs = {
        "slug": f"offre-{uuid.uuid4().hex[:8]}",
        "intitule": "Offre de test",
        "description": "Description",
        "prix_centimes": 10_000,
        "duree_jours": 5,
    }
    valeurs.update(kwargs)
    return Offre(**valeurs)


def test_catalogue_initial_contient_quatre_offres_actives():
    slugs = set(Offre.objects.actives().values_list("slug", flat=True))
    assert {
        "analyse-vulnerabilites",
        "audit-cloud",
        "surveillance-soc",
        "test-intrusion",
    } <= slugs


def test_identifiant_uuid_non_enumerable():
    offre = _offre()
    offre.save()
    assert isinstance(offre.pk, uuid.UUID)


@pytest.mark.parametrize(
    "champs",
    [
        {"prix_centimes": 0},
        {"prix_centimes": 99},
        {"prix_centimes": 10_000_001},
        {"duree_jours": 0},
        {"duree_jours": 366},
        {"devise": "btc"},
    ],
)
def test_contrainte_base_refuse_valeurs_hors_bornes(champs):
    """Même en contournant les validateurs (save direct), la base refuse."""
    with pytest.raises(IntegrityError), transaction.atomic():
        _offre(**champs).save()


@pytest.mark.parametrize(
    "champs", [{"prix_centimes": 50}, {"duree_jours": 400}]
)
def test_validation_modele_refuse_valeurs_hors_bornes(champs):
    with pytest.raises(ValidationError):
        _offre(**champs).full_clean()


def test_devise_normalisee_en_minuscules():
    offre = _offre(devise=" EUR ")
    offre.save()
    offre.refresh_from_db()
    assert offre.devise == "eur"


def test_offre_inactive_absente_du_catalogue_public():
    offre = _offre(active=False)
    offre.save()
    assert not Offre.objects.actives().filter(pk=offre.pk).exists()


def test_offre_commandee_ne_peut_pas_etre_supprimee():
    """PROTECT : l'historique des commandes n'est jamais perdu."""
    offre = _offre()
    offre.save()
    client = User.objects.create_user(email="c@exemple.com", password="Motdepasse1")
    Commande.objects.creer(
        client=client,
        offre=offre,
        perimetre_type="domaine",
        perimetre_valeur="exemple-fictif.com",
    )
    with pytest.raises(ProtectedError):
        offre.delete()
