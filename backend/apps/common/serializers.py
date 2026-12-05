"""
Outils communs aux serializers P3 (catalogue, missions, rapports).

StrictFieldsMixin : refuse toute clé inconnue dans le corps de la requête.
Par défaut DRF ignore silencieusement les champs non déclarés ; ici une
tentative d'affectation massive (« mass assignment », API3/API6, T05/T09/T17)
comme ``{"montant_centimes": 1}`` ou ``{"etat": "payee"}`` est rejetée
explicitement avec une erreur 400, ce qui la rend visible et testable.
"""

from rest_framework import serializers


class StrictFieldsMixin:
    def to_internal_value(self, data):
        if hasattr(data, "keys"):
            autorises = {
                nom for nom, champ in self.fields.items() if not champ.read_only
            }
            inconnus = sorted(set(data.keys()) - autorises)
            if inconnus:
                raise serializers.ValidationError(
                    {cle: ["Champ non autorisé."] for cle in inconnus}
                )
        return super().to_internal_value(data)


class ErreurSerializer(serializers.Serializer):
    """Format des erreurs renvoyées par l'API (documentation OpenAPI)."""

    detail = serializers.CharField()
