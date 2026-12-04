"""Serializers des commandes (EF-08, EF-09).

- CommandeCreationSerializer : n'accepte que l'offre et le périmètre.
  Toute autre clé (montant, état, client...) est rejetée (StrictFieldsMixin).
- CommandeSerializer : lecture seule, aucune donnée d'un autre utilisateur.
"""

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import APIException

from apps.catalogue.models import Offre
from apps.common.serializers import StrictFieldsMixin

from .models import (
    PERIMETRE_MAX,
    TRANSITIONS_ADMIN,
    Commande,
    EtatCommande,
    QuotaDepasse,
    TypePerimetre,
)


class QuotaCommandesDepasse(APIException):
    status_code = 429
    default_detail = "Trop de commandes en attente de paiement."
    default_code = "quota_commandes"


class OffreResumeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Offre
        fields = ("id", "slug", "intitule", "duree_jours")
        read_only_fields = fields


class CommandeSerializer(serializers.ModelSerializer):
    offre = OffreResumeSerializer(read_only=True)
    etat_libelle = serializers.CharField(source="get_etat_display", read_only=True)

    class Meta:
        model = Commande
        fields = (
            "id",
            "offre",
            "montant_centimes",
            "devise",
            "perimetre_type",
            "perimetre_valeur",
            "etat",
            "etat_libelle",
            "created_at",
            "payee_le",
            "demarree_le",
            "livree_le",
            "cloturee_le",
        )
        read_only_fields = fields


class CommandeCreationSerializer(StrictFieldsMixin, serializers.Serializer):
    # Seules les offres actives sont sélectionnables ; une offre inactive ou
    # inexistante donne la même erreur (pas d'énumération du catalogue caché).
    offre = serializers.PrimaryKeyRelatedField(queryset=Offre.objects.actives())
    perimetre_type = serializers.ChoiceField(choices=TypePerimetre.choices)
    # trim_whitespace=False : un « \n » final ne doit pas être retiré en
    # silence par DRF mais refusé par la validation du modèle.
    perimetre_valeur = serializers.CharField(
        max_length=PERIMETRE_MAX, trim_whitespace=False
    )

    def create(self, validated_data):
        request = self.context["request"]
        try:
            return Commande.objects.creer(
                client=request.user,
                offre=validated_data["offre"],
                perimetre_type=validated_data["perimetre_type"],
                perimetre_valeur=validated_data["perimetre_valeur"],
                request=request,
            )
        except QuotaDepasse as exc:
            raise QuotaCommandesDepasse() from exc
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                {"perimetre_valeur": exc.messages}
                if (getattr(exc, "code", None) or "").startswith("perimetre")
                else {"non_field_errors": exc.messages}
            ) from exc

    def to_representation(self, instance):
        return CommandeSerializer(instance, context=self.context).data


class CommandeAdminSerializer(CommandeSerializer):
    """Vue administrateur : ajoute l'identité du client et l'étape suivante
    possible. Toujours en lecture seule."""

    client_id = serializers.UUIDField(source="client.id", read_only=True)
    client_email = serializers.EmailField(source="client.email", read_only=True)
    transition_possible = serializers.SerializerMethodField()
    rapport_attendu = serializers.SerializerMethodField()

    class Meta(CommandeSerializer.Meta):
        fields = (
            *CommandeSerializer.Meta.fields,
            "client_id",
            "client_email",
            "transition_possible",
            "rapport_attendu",
        )
        read_only_fields = fields

    def get_transition_possible(self, obj) -> str | None:
        return TRANSITIONS_ADMIN.get(obj.etat)

    def get_rapport_attendu(self, obj) -> bool:
        """Vrai si l'étape suivante est le dépôt du rapport (livraison)."""
        return obj.etat == EtatCommande.EN_COURS


class TransitionSerializer(StrictFieldsMixin, serializers.Serializer):
    etat = serializers.ChoiceField(choices=EtatCommande.choices)
