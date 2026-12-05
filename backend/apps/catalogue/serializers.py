"""Serializers du catalogue (EF-07, EF-12).

Deux serializers distincts plutôt qu'un seul avec des conditions :
- OffrePubliqueSerializer : lecture seule, exposé à tous ;
- OffreAdminSerializer : écriture réservée à l'administrateur.
"""

from rest_framework import serializers

from apps.common.serializers import StrictFieldsMixin

from .models import Offre


class OffrePubliqueSerializer(serializers.ModelSerializer):
    class Meta:
        model = Offre
        fields = (
            "id",
            "slug",
            "intitule",
            "description",
            "prix_centimes",
            "devise",
            "duree_jours",
        )
        read_only_fields = fields


class OffreAdminSerializer(StrictFieldsMixin, serializers.ModelSerializer):
    devise = serializers.ChoiceField(choices=["eur", "mad", "usd"], default="eur")

    class Meta:
        model = Offre
        fields = (
            "id",
            "slug",
            "intitule",
            "description",
            "prix_centimes",
            "devise",
            "duree_jours",
            "active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_intitule(self, valeur):
        return _texte_sans_controle(valeur.strip())

    def validate_description(self, valeur):
        return _texte_sans_controle(valeur.strip(), autoriser_sauts=True)

    def validate_slug(self, valeur):
        # Le slug sert de clé stable (données de démo, journal d'audit) :
        # il ne change plus une fois l'offre créée.
        if self.instance is not None and valeur != self.instance.slug:
            raise serializers.ValidationError("Le slug n'est pas modifiable.")
        return valeur


def _texte_sans_controle(valeur, autoriser_sauts=False):
    permis = {"\n", "\r"} if autoriser_sauts else set()
    if any((ord(c) < 32 and c not in permis) or ord(c) == 127 for c in valeur):
        raise serializers.ValidationError("Caractère non autorisé.")
    if not valeur:
        raise serializers.ValidationError("Ce champ ne peut pas être vide.")
    return valeur
