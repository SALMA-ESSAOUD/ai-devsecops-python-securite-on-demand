"""
Modèle de protection anti-rejeu pour les événements Stripe (tâche 1.4).

ProcessedStripeEvent garantit qu'un event_id Stripe ne peut être traité
qu'une seule fois, même en cas d'accès concurrent, grâce à la contrainte
d'unicité et à la capture de IntegrityError.
"""
import uuid
from typing import ClassVar

from django.db import IntegrityError, models, transaction


class ProcessedStripeEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_id = models.CharField(max_length=255, unique=True)
    event_type = models.CharField(max_length=255)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering: ClassVar[list[str]] = ["-received_at"]

    def __str__(self):
        return f"{self.event_type} ({self.event_id})"


def record_stripe_event(event_id: str, event_type: str) -> bool:
    """Enregistre un événement Stripe de façon atomique.

    Retourne True si l'enregistrement réussit, False si l'event_id existe
    déjà (IntegrityError sur la contrainte unique).
    N'utilise jamais le pattern « if exists() then create » (TOCTOU).
    """
    try:
        with transaction.atomic():
            ProcessedStripeEvent.objects.create(
                event_id=event_id,
                event_type=event_type,
            )
        return True
    except IntegrityError:
        return False
