"""
API de suivi des missions côté administrateur (EF-09).

  GET  /api/commandes/admin/                     toutes les commandes
       ?etat=<etat>   filtre par état (valeur contrôlée)
       ?client=<uuid> filtre par client (UUID contrôlé)
  GET  /api/commandes/admin/<uuid>/              détail
  POST /api/commandes/admin/<uuid>/transition/   {"etat": "<état suivant>"}

Règles :
- accès réservé aux administrateurs actifs (API5, ENF-S03) ;
- la transition passe par Commande.changer_etat() : machine à états stricte,
  UPDATE conditionnel (pas de double transition concurrente) et journal
  d'audit, succès comme refus ;
- transition invalide ou concurrente : 409 Conflict ;
- l'état « payée » ne s'obtient jamais ici, seulement par le webhook signé.
"""

import uuid
from typing import ClassVar

from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.introuvable import Introuvable404Mixin, objet_ou_404
from apps.common.permissions import EstAdministrateur
from apps.common.serializers import ErreurSerializer

from .models import Commande, EtatCommande, TransitionInterdite
from .serializers import CommandeAdminSerializer, TransitionSerializer

_ERR = OpenApiResponse(ErreurSerializer)
_ERREURS = {401: _ERR, 403: _ERR}


def _commandes():
    return Commande.objects.select_related("offre", "client")


@extend_schema_view(
    get=extend_schema(
        parameters=[
            OpenApiParameter("etat", str, enum=EtatCommande.values),
            OpenApiParameter("client", uuid.UUID),
        ],
        responses={
            200: CommandeAdminSerializer(many=True),
            400: OpenApiResponse(description="Filtre invalide"),
            **_ERREURS,
        },
    )
)
class CommandeAdminListView(generics.ListAPIView):
    permission_classes: ClassVar[list] = [EstAdministrateur]
    serializer_class = CommandeAdminSerializer

    def get_queryset(self):
        qs = _commandes()
        etat = self.request.query_params.get("etat")
        client = self.request.query_params.get("client")
        # Filtres validés explicitement : une valeur inconnue donne une
        # erreur 400 plutôt qu'une liste vide ambiguë.
        if etat is not None:
            if etat not in EtatCommande.values:
                raise ValidationError({"etat": ["Valeur non autorisée."]})
            qs = qs.filter(etat=etat)
        if client is not None:
            try:
                qs = qs.filter(client_id=uuid.UUID(client))
            except ValueError as exc:
                raise ValidationError({"client": ["UUID invalide."]}) from exc
        return qs


@extend_schema_view(
    get=extend_schema(responses={200: CommandeAdminSerializer, 404: _ERR, **_ERREURS})
)
class CommandeAdminDetailView(Introuvable404Mixin, generics.RetrieveAPIView):
    permission_classes: ClassVar[list] = [EstAdministrateur]
    serializer_class = CommandeAdminSerializer

    def get_queryset(self):
        return _commandes()


class CommandeTransitionView(APIView):
    permission_classes: ClassVar[list] = [EstAdministrateur]

    @extend_schema(
        request=TransitionSerializer,
        responses={
            200: CommandeAdminSerializer,
            400: OpenApiResponse(description="Données invalides"),
            404: _ERR,
            409: _ERR,
            **_ERREURS,
        },
    )
    def post(self, request, pk):
        entree = TransitionSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        commande = objet_ou_404(_commandes(), pk=pk)
        try:
            commande.changer_etat(
                entree.validated_data["etat"], acteur=request.user, request=request
            )
        except TransitionInterdite:
            return Response(
                {"detail": "Transition non autorisée depuis l'état courant."},
                status=status.HTTP_409_CONFLICT,
            )
        commande.refresh_from_db()
        return Response(CommandeAdminSerializer(commande).data)
