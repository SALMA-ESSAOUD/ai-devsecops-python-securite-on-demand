"""
Verrouillage temporaire par compte (ENF-S02, menace T01 bourrage d'identifiants).

Le throttle DRF ``LoginRateThrottle`` limite par adresse IP. Il ne suffit pas
contre une attaque distribuée (plusieurs IP sur un même compte). Ce module
compte les échecs par compte : après ``MAX_ECHECS`` échecs dans la fenêtre,
le compte est bloqué pendant ``DUREE_SECONDES``, même avec le bon mot de passe.

Le compteur est indexé par l'email normalisé, qu'il existe ou non : un compte
inexistant se comporte exactement comme un compte existant (pas d'énumération,
EF-05). Les échecs du second facteur (code TOTP) comptent aussi.

Le compteur vit dans le cache partagé (DatabaseCache, voir settings.CACHES) :
il est commun à tous les workers gunicorn. Un cache en mémoire par processus
le répartirait entre les workers et donnerait plus d'essais à l'attaquant.
"""
import hashlib

from django.core.cache import cache

MAX_ECHECS = 5
DUREE_SECONDES = 15 * 60


def _cle(identifiant: str) -> str:
    # Empreinte : l'email n'apparaît pas en clair dans les clés du cache.
    normalise = (identifiant or "").strip().lower()
    return "auth-echecs:" + hashlib.sha256(normalise.encode()).hexdigest()


def est_verrouille(identifiant: str) -> bool:
    return cache.get(_cle(identifiant), 0) >= MAX_ECHECS


def enregistrer_echec(identifiant: str) -> int:
    """Incrémente le compteur et renvoie le nombre d'échecs dans la fenêtre."""
    cle = _cle(identifiant)
    # add() n'écrase pas une valeur existante : la fenêtre part du 1er échec.
    if cache.add(cle, 1, DUREE_SECONDES):
        return 1
    try:
        return cache.incr(cle)
    except ValueError:  # clé expirée entre add() et incr()
        cache.set(cle, 1, DUREE_SECONDES)
        return 1


def reinitialiser(identifiant: str) -> None:
    cache.delete(_cle(identifiant))
