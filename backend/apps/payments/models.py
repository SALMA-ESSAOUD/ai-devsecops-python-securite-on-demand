"""
Modèle de protection anti-rejeu pour les événements Stripe (tâche 1.4).

ProcessedStripeEvent garantit qu'un event_id Stripe ne peut être traité
qu'une seule fois, même en cas d'accès concurrent, grâce à la contrainte
d'unicité et à la capture de IntegrityError.
"""
import datetime
import uuid
from typing import ClassVar

from django.conf import settings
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


class Recu(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    commande = models.OneToOneField(
        "missions.Commande",
        on_delete=models.CASCADE,
        related_name="recu",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="recus",
    )
    montant_centimes = models.PositiveIntegerField()
    devise = models.CharField(max_length=3, default="eur")
    reference_stripe = models.CharField(max_length=255)
    emis_le = models.DateTimeField(auto_now_add=True)
    numero = models.CharField(max_length=32, unique=True, blank=True)

    class Meta:
        ordering: ClassVar[list[str]] = ["-emis_le"]

    def save(self, *args, **kwargs):
        if not self.numero:
            today = datetime.date.today()
            # Génère le numéro dans une boucle de retry pour gérer les
            # collisions sous concurrence (IntegrityError sur unique=True).
            # Pas de SELECT FOR UPDATE : on laisse la contrainte DB garantir
            # l'unicité et on réessaie avec un compteur incrémenté.
            for tentative in range(10):
                count = Recu.objects.filter(emis_le__date=today).count()
                self.numero = (
                    f"REC-{today.strftime('%Y%m%d')}-{count + 1 + tentative:04d}"
                )
                try:
                    super().save(*args, **kwargs)
                    return
                except IntegrityError:
                    # Numéro déjà pris par un autre worker concurrent.
                    continue
            raise IntegrityError(
                "Impossible de générer un numéro de reçu unique après 10 tentatives."
            )
        else:
            super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.numero} — {self.user}"
