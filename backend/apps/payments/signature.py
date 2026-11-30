"""
Vérification de la signature du webhook Stripe (tâche 1.4).

N'importe pas stripe_client afin d'éviter l'effet de bord de configurer
stripe.api_key à l'import.
"""
import stripe
from django.conf import settings


class InvalidWebhookSignature(Exception):
    """Levée quand la signature Stripe est invalide, falsifiée ou trop ancienne."""


def verify_webhook_signature(
    payload: bytes,
    stripe_signature: str,
) -> stripe.Event:
    """Vérifie la signature d'un webhook Stripe.

    Retourne l'événement Stripe si la signature est valide.
    Lève InvalidWebhookSignature dans tous les cas d'échec :
    signature invalide, falsifiée, horodatage trop ancien (> 300 s),
    en-tête absent ou mal formé.
    """
    try:
        return stripe.Webhook.construct_event(
            payload,
            stripe_signature,
            settings.STRIPE_WEBHOOK_SECRET,
            tolerance=300,
        )
    except (stripe.error.SignatureVerificationError, ValueError) as exc:
        raise InvalidWebhookSignature(str(exc)) from exc
