"""Serializers pour l'API de paiement (tâche 2.4)."""
from typing import ClassVar

from rest_framework import serializers

from apps.payments.models import Recu


class CreatePaymentIntentSerializer(serializers.Serializer):
    commande_id = serializers.UUIDField()


_RECU_FIELDS: ClassVar[list[str]] = [
    "id",
    "numero",
    "commande_id",
    "montant_centimes",
    "devise",
    "reference_stripe",
    "emis_le",
    "montant_formate",
]


class RecuSerializer(serializers.ModelSerializer):
    commande_id = serializers.UUIDField(source="commande.id", read_only=True)
    montant_formate = serializers.SerializerMethodField()

    class Meta:
        model = Recu
        fields: ClassVar[list[str]] = _RECU_FIELDS
        read_only_fields: ClassVar[list[str]] = _RECU_FIELDS

    def get_montant_formate(self, obj):
        return f"{obj.montant_centimes / 100:.2f} {obj.devise.upper()}"
