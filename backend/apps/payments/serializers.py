"""Serializers pour l'API de paiement (tâche 2.4)."""
from rest_framework import serializers


class CreatePaymentIntentSerializer(serializers.Serializer):
    commande_id = serializers.UUIDField()
