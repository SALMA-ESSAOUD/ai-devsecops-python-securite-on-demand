"""
Service de traitement des paiements Stripe confirmés (tâche 2.4).

mark_commande_paid est appelé uniquement depuis le webhook Stripe, après
vérification de signature et déduplication via ProcessedStripeEvent.
"""
import logging
from uuid import UUID

from apps.missions.models import Commande, EtatCommande, TransitionInterdite
from apps.payments.models import Recu

logger = logging.getLogger(__name__)


def mark_commande_paid(commande_id: str, payment_intent_id: str = "") -> None:
    """Marque une commande comme payée à partir de son identifiant UUID.

    Idempotent : si la commande est déjà à l'état PAYEE, rien n'est fait.
    Les erreurs (format invalide, commande introuvable, transition refusée)
    sont loguées en WARNING sans lever d'exception, pour ne pas provoquer
    de réponse 5xx vers Stripe.
    """
    try:
        UUID(commande_id)
    except ValueError:
        logger.warning("mark_commande_paid: UUID invalide %r", commande_id)
        return

    try:
        commande = Commande.objects.get(pk=commande_id)
    except Commande.DoesNotExist:
        logger.warning("mark_commande_paid: commande introuvable %r", commande_id)
        return

    if commande.etat == EtatCommande.PAYEE:
        return

    try:
        commande.marquer_payee()
    except TransitionInterdite as exc:
        logger.warning(
            "mark_commande_paid: transition refusée pour %s — %s", commande_id, exc
        )
        return

    # Transition réussie — émettre le reçu
    # reference_stripe stocke le payment_intent_id Stripe (pi_...) si fourni,
    # sinon l'ID de commande comme fallback.
    Recu.objects.get_or_create(
        commande=commande,
        defaults={
            "user": commande.client,
            "montant_centimes": commande.montant_centimes,
            "devise": commande.devise,
            "reference_stripe": payment_intent_id or commande_id,
        },
    )
