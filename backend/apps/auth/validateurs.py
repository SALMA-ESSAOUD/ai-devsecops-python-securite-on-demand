"""
Règles des nouveaux mots de passe (ENF-S01, ASVS 5.0 V6.2).

Utilisées par AUTH_PASSWORD_VALIDATORS : inscription, réinitialisation,
changement de mot de passe et ``createsuperuser``. La longueur protège mieux
qu'une règle de composition (NIST SP 800-63B) : aucune majuscule, aucun chiffre
ni symbole n'est imposé.
"""
import gzip
import re
from functools import cache
from pathlib import Path

from django.contrib.auth.password_validation import CommonPasswordValidator
from django.core.exceptions import ValidationError

LONGUEUR_MAX = 128

# 20 000 mots de passe divulgués de 12 caractères ou plus (ASVS 5.0 V6.2.4).
# Origine et génération : docs/asvs/generer_liste_mots_de_passe.py.
FICHIER_LONGS = Path(__file__).with_name("mots_de_passe_longs.txt.gz")

# Mots liés au projet, trop faciles à deviner (documentés dans docs/iam.md).
MOTS_INTERDITS = ("secondemand", "cybersecurite", "administrateur")


@cache
def mots_de_passe_longs():
    """Lue une seule fois par processus."""
    with gzip.open(FICHIER_LONGS, "rt", encoding="utf-8") as fichier:
        return frozenset(fichier.read().split("\n"))


class LongueurMaximale:
    """Refuse au-delà de 128 caractères (coût du hachage, ASVS 4.0.2 2.1.2)."""

    def validate(self, password, user=None):
        if len(password) > LONGUEUR_MAX:
            raise ValidationError(
                f"Le mot de passe ne doit pas dépasser {LONGUEUR_MAX} caractères.",
                code="password_too_long",
            )

    def get_help_text(self):
        return f"{LONGUEUR_MAX} caractères au maximum."


class MotDePasseCourant(CommonPasswordValidator):
    """Liste de Django (20 000 mots de passe, courts pour la plupart), liste de
    mots de passe longs, et variantes simples : « Password1234! » est refusé
    parce que « password » est dans la liste."""

    def validate(self, password, user=None):
        super().validate(password, user)
        entier = password.lower().strip()
        racine = re.sub(r"[\W\d_]+$", "", entier)
        if racine in self.passwords or mots_de_passe_longs() & {entier, racine}:
            raise ValidationError(
                "Ce mot de passe est trop courant.", code="password_too_common"
            )


class MotsDuContexte:
    """Refuse les mots de passe construits sur le nom du projet."""

    def validate(self, password, user=None):
        if any(mot in password.lower() for mot in MOTS_INTERDITS):
            raise ValidationError(
                "Le mot de passe ne doit pas contenir le nom du service.",
                code="password_context_word",
            )

    def get_help_text(self):
        return "Ne doit pas contenir le nom du service."
