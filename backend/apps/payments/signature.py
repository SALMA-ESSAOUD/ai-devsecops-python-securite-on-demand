"""
Vérification de la signature des webhooks Hyperswitch (TP2, partie 5).

Hyperswitch signe le corps brut de chaque webhook avec HMAC-SHA512 et la
« Payment Response Hash Key » du profil, puis place le condensat hexadécimal
dans l'en-tête ``X-Webhook-Signature-512``.

La signature ne contient pas d'horodatage : la protection contre le rejeu
repose sur la déduplication par ``event_id`` (models.record_payment_event)
et sur la relecture du paiement par l'API avant toute livraison.
"""
import hashlib
import hmac

from django.conf import settings

# Longueur minimale de clé demandée par le TP (32 caractères).
LONGUEUR_MIN_CLE = 32


class InvalidWebhookSignature(Exception):
    """Signature absente, mal formée, falsifiée, ou clé non configurée."""


def signature_attendue(payload: bytes, cle: str) -> str:
    return hmac.new(cle.encode(), payload, hashlib.sha512).hexdigest()


def verify_webhook_signature(payload: bytes, signature: str) -> None:
    """Vérifie la signature HMAC-SHA512 d'un webhook Hyperswitch.

    Lève InvalidWebhookSignature dans tous les cas d'échec. La comparaison se
    fait en temps constant (hmac.compare_digest) pour ne rien révéler de la
    signature attendue par le temps de réponse.
    """
    cle = settings.HYPERSWITCH_WEBHOOK_KEY
    if not cle or len(cle) < LONGUEUR_MIN_CLE:
        # Fail closed : sans clé solide, aucun webhook n'est accepté.
        raise InvalidWebhookSignature("Clé de signature non configurée.")
    if not signature:
        raise InvalidWebhookSignature("En-tête de signature absent.")
    recue = signature.strip().lower()
    if not hmac.compare_digest(recue, signature_attendue(payload, cle)):
        raise InvalidWebhookSignature("Signature invalide.")
