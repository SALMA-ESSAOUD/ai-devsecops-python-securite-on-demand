"""
Génération et vérification des tokens de réinitialisation du mot de passe.

Implémentation : HMAC-SHA256 sur (user_id + timestamp + hash_mdp_actuel).
Le hash du mot de passe actuel est inclus dans la signature : le token est
automatiquement invalidé dès que le mot de passe change (EF-05).

Durée de validité : 15 minutes (ENF conforme à EF-05).
"""
import hashlib
import hmac
import time

from django.conf import settings


EXPIRY_SECONDS = 15 * 60  # 15 minutes


def _signature(user, timestamp: int) -> str:
    """Calcule la signature HMAC du token."""
    message = f"{user.pk}:{timestamp}:{user.password}"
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
