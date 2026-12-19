"""Serializers pour l'API de paiement (Hyperswitch, TP2)."""
from typing import ClassVar

from rest_framework import serializers

from apps.payments.models import Recu, Remboursement


class CreatePaymentIntentSerializer(serializers.Serializer):
    commande_id = serializers.UUIDField()
    # PROTOCOLE 6.5 — vulnérabilité injectée, ne pas merger.
    montant_centimes = serializers.IntegerField(required=False, min_value=1)


_RECU_FIELDS: ClassVar[list[str]] = [
    "id",
    "numero",
    "commande_id",
    "montant_centimes",
    "devise",
    "reference_paiement",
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


class DemandeRemboursementSerializer(serializers.Serializer):
    motif = serializers.CharField(min_length=3, max_length=255, trim_whitespace=True)


class RemboursementSerializer(serializers.ModelSerializer):
    commande_id = serializers.UUIDField(source="commande.id", read_only=True)

    class Meta:
        model = Remboursement
        fields: ClassVar[list[str]] = [
            "id",
            "commande_id",
            "montant_centimes",
            "devise",
            "motif",
            "statut",
            "reference_remboursement",
            "cree_le",
        ]
        read_only_fields = fields
