"""
Jetons envoyés par e-mail : réinitialisation du mot de passe (EF-05) et
changement d'adresse (EF-06).

Implémentation : HMAC-SHA256 sur (user_id + timestamp + hash_mdp_actuel + email).
Le hash du mot de passe et l'adresse actuels sont inclus dans la signature : un
token est invalidé dès que l'un des deux change.

Durée de validité : 15 minutes (ENF conforme à EF-05).
"""
import hashlib
import hmac
import time

from django.conf import settings
from django.core import signing
from django.utils.crypto import constant_time_compare, salted_hmac


EXPIRY_SECONDS = 15 * 60  # 15 minutes


def _signature(user, timestamp: int) -> str:
    """Calcule la signature HMAC du token."""
    message = f"{user.pk}:{timestamp}:{user.password}:{user.email}"
    return hmac.new(
        settings.SECRET_KEY.encode(),
        message.encode(),
        hashlib.sha256,
    ).hexdigest()


def generate_reset_token(user) -> str:
    """Retourne un token signé de la forme '<timestamp>:<signature>'."""
    timestamp = int(time.time())
    sig = _signature(user, timestamp)
    return f"{timestamp}:{sig}"


def verify_reset_token(user, token: str) -> bool:
    """
    Vérifie le token. Retourne True si valide et non expiré.
    Ne lève jamais d'exception.
    """
    try:
        parts = token.split(":")
        if len(parts) != 2:
            return False
        timestamp_str, sig = parts
        timestamp = int(timestamp_str)
        # Vérifie l'expiration
        if int(time.time()) - timestamp > EXPIRY_SECONDS:
            return False
        # Vérifie la signature (comparaison à temps constant)
        expected = _signature(user, timestamp)
        return hmac.compare_digest(expected, sig)
    except Exception:
        return False


# ── Changement d'adresse e-mail ───────────────────────────────────────────────

_SEL_EMAIL = "secondemand.changement-email"


def _empreinte_compte(user) -> str:
    return salted_hmac(
        _SEL_EMAIL, f"{user.pk}:{user.password}:{user.email}", algorithm="sha256"
    ).hexdigest()


def generer_jeton_email(user, nouvel_email: str) -> str:
    """Jeton signé : ce compte, dans son état actuel, prend cette adresse."""
    return signing.dumps(
        [str(user.pk), nouvel_email, _empreinte_compte(user)], salt=_SEL_EMAIL
    )


def lire_jeton_email(jeton: str) -> tuple[str, str, str] | None:
    """(id du compte, nouvelle adresse, empreinte), ou None si invalide ou expiré."""
    try:
        uid, email, empreinte = signing.loads(
            jeton, salt=_SEL_EMAIL, max_age=EXPIRY_SECONDS
        )
    except signing.BadSignature:
        return None
    return uid, email, empreinte


def jeton_email_actuel(user, empreinte: str) -> bool:
    """Faux si le mot de passe ou l'adresse a changé depuis (usage unique)."""
    return constant_time_compare(_empreinte_compte(user), empreinte)
