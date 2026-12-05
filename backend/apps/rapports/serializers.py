"""Serializers des rapports : métadonnées uniquement, jamais le contenu
ni la clé enveloppée ni le nom de stockage."""

from rest_framework import serializers

from .models import Rapport


class RapportSerializer(serializers.ModelSerializer):
    commande = serializers.UUIDField(source="commande_id", read_only=True)
    nom_fichier = serializers.CharField(source="nom_telechargement", read_only=True)

    class Meta:
        model = Rapport
        fields = (
            "id",
            "commande",
            "nom_fichier",
            "empreinte_sha256",
            "taille_octets",
            "depose_le",
        )
        read_only_fields = fields


class LienTelechargementSerializer(serializers.Serializer):
    url = serializers.CharField()
    expire_le = serializers.DateTimeField()
