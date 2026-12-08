"""
Journaux applicatifs structurés (ENF-S13).

- ``JsonFormatter`` : une ligne JSON par événement, lisible par un collecteur
  (Loki, ELK...) sans expression régulière fragile.
- ``FiltreDonneesSensibles`` : masque les mots de passe, jetons, en-têtes
  d'autorisation et données de carte avant l'écriture, qu'ils soient passés
  dans ``extra=`` ou glissés dans le message.

Bibliothèque standard uniquement : aucune dépendance supplémentaire.
"""
import json
import logging
import re
from datetime import UTC, datetime

MASQUE = "***"

# Fragments de nom de clé considérés comme sensibles (comparaison en minuscules).
CLES_SENSIBLES = (
    "password",
    "mot_de_passe",
    "mdp",
    "token",
    "jeton",
    "secret",
    "authorization",
    "cookie",
    "api_key",
    "apikey",
    "card",
    "carte",
    "cvc",
    "cvv",
    "iban",
    "otp",
    "code_totp",
)

_MOTIFS = (
    # En-tête Authorization: Bearer xxx / Basic xxx
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]+"), r"\1 " + MASQUE),
    # JWT nu (trois segments base64url)
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
        MASQUE,
    ),
    # Clés Stripe et similaires
    (re.compile(r"\b(sk|rk|whsec|pk)_(live|test)?_?[A-Za-z0-9]{8,}"), MASQUE),
    # Numéro de carte : 13 à 19 chiffres, espaces ou tirets autorisés
    (re.compile(r"\b(?:\d[ -]?){12,18}\d\b"), MASQUE),
    # cle=valeur ou "cle": "valeur" pour une clé sensible
    (
        re.compile(
            r"(?i)([\"']?(?:" + "|".join(CLES_SENSIBLES) + r")[a-z_]*[\"']?"
            r"\s*[:=]\s*)([\"']?)[^\s\"',;&}]+"
        ),
        r"\1\2" + MASQUE,
    ),
)

# Attributs standard d'un LogRecord : tout le reste vient de extra=.
_ATTRIBUTS_STANDARD = frozenset(
    vars(logging.LogRecord("", 0, "", 0, "", None, None)).keys()
) | {"message", "asctime"}


def est_cle_sensible(cle: str) -> bool:
    cle = str(cle).lower()
    return any(fragment in cle for fragment in CLES_SENSIBLES)


def masquer_texte(texte: str) -> str:
    for motif, remplacement in _MOTIFS:
        texte = motif.sub(remplacement, texte)
    return texte


def masquer(valeur, profondeur: int = 0):
    """Masque récursivement dicts, listes et chaînes."""
    if profondeur > 5:
        return MASQUE
    if isinstance(valeur, dict):
        return {
            k: MASQUE if est_cle_sensible(k) else masquer(v, profondeur + 1)
            for k, v in valeur.items()
        }
    if isinstance(valeur, list | tuple | set):
        return [masquer(v, profondeur + 1) for v in valeur]
    if isinstance(valeur, str):
        return masquer_texte(valeur)
    return valeur


class FiltreDonneesSensibles(logging.Filter):
    """Réécrit le message et les champs extra avant tout formatage."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # arguments incohérents : on garde le gabarit brut
            message = str(record.msg)
        record.msg = masquer_texte(message)
        record.args = None
        for cle in list(vars(record)):
            if cle in _ATTRIBUTS_STANDARD:
                continue
            valeur = getattr(record, cle)
            setattr(record, cle, MASQUE if est_cle_sensible(cle) else masquer(valeur))
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        donnees = {
            "horodatage": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "niveau": record.levelname,
            "journal": record.name,
            "message": record.getMessage(),
        }
        for cle, valeur in vars(record).items():
            if cle not in _ATTRIBUTS_STANDARD:
                donnees[cle] = valeur
        if record.exc_info:
            donnees["exception"] = masquer_texte(self.formatException(record.exc_info))
        return json.dumps(donnees, ensure_ascii=False, default=str)
