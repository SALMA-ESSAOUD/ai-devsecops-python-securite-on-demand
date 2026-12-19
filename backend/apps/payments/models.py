"""
Modèles du module de paiement (orchestrateur Hyperswitch, TP2).

- ProcessedPaymentEvent : anti-rejeu, un event_id de webhook n'est traité
  qu'une fois, même en cas d'accès concurrent (contrainte d'unicité).
- Recu : reçu émis quand un paiement est confirmé.
- Remboursement : au plus un remboursement par commande (OneToOne), créé
  par un administrateur et tracé dans le journal d'audit.
"""
import datetime
import uuid
from typing import ClassVar

from django.conf import settings
from django.db import IntegrityError, models, transaction


class ProcessedPaymentEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_id = models.CharField(max_length=255, unique=True)
    event_type = models.CharField(max_length=255)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering: ClassVar[list[str]] = ["-received_at"]

    def __str__(self):
        return f"{self.event_type} ({self.event_id})"


def record_payment_event(event_id: str, event_type: str) -> bool:
    """Enregistre un événement de webhook de façon atomique.

    Retourne True si l'enregistrement réussit, False si l'event_id existe
    déjà (IntegrityError sur la contrainte unique).
    N'utilise jamais le pattern « if exists() then create » (TOCTOU).
    """
    try:
        with transaction.atomic():
            ProcessedPaymentEvent.objects.create(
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
    devise = models.CharField(max_length=3, default="mad")
    # Identifiant du paiement chez l'orchestrateur (pay_…).
    reference_paiement = models.CharField(max_length=255)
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
                    with transaction.atomic():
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


class StatutRemboursement(models.TextChoices):
    EN_COURS = "en_cours", "En cours"
    REUSSI = "reussi", "Réussi"
    ECHEC = "echec", "Échec"


class Remboursement(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # OneToOne : un second remboursement de la même commande est impossible,
    # même sous concurrence (contrainte d'unicité en base).
    commande = models.OneToOneField(
        "missions.Commande",
        on_delete=models.PROTECT,
        related_name="remboursement",
    )
    montant_centimes = models.PositiveIntegerField()
    devise = models.CharField(max_length=3)
    motif = models.CharField(max_length=255)
    statut = models.CharField(
        max_length=16,
        choices=StatutRemboursement.choices,
        default=StatutRemboursement.EN_COURS,
    )
    # refund_id attribué par Hyperswitch (ref_…), vide tant que l'appel n'a
    # pas abouti.
    reference_remboursement = models.CharField(max_length=255, blank=True)
    demande_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="remboursements_demandes",
    )
    cree_le = models.DateTimeField(auto_now_add=True)
    maj_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering: ClassVar[list[str]] = ["-cree_le"]

    def __str__(self):
        return f"Remboursement {self.commande_id} ({self.statut})"
