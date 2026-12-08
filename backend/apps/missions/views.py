"""
API des commandes côté client (EF-08).

  GET  /api/commandes/          commandes du client connecté (paginées)
  POST /api/commandes/          nouvelle commande {offre, perimetre_type,
                                perimetre_valeur} ; montant calculé serveur
  GET  /api/commandes/<uuid>/   détail, uniquement si le client en est
                                propriétaire (404 sinon : on ne révèle pas
                                l'existence de la commande d'un autre client)

Pas de PUT, PATCH ni DELETE : une commande ne se modifie pas et l'état
n'évolue que par le webhook de paiement ou l'administrateur (EF-09).
"""

from typing import ClassVar

from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import generics

from apps.common.introuvable import Introuvable404Mixin
from apps.common.permissions import EstClient
from apps.common.serializers import ErreurSerializer
from apps.common.throttles import CreationCommandeThrottle

from .models import Commande
from .serializers import CommandeCreationSerializer, CommandeSerializer


_ERR = OpenApiResponse(ErreurSerializer)
_ERREURS_LECTURE = {401: _ERR, 403: _ERR, 404: _ERR}


@extend_schema_view(
    get=extend_schema(
        responses={200: CommandeSerializer(many=True), **_ERREURS_LECTURE}
    ),
    post=extend_schema(
        request=CommandeCreationSerializer,
        responses={
            201: CommandeSerializer,
            400: OpenApiResponse(description="Données invalides"),
            401: _ERR,
            403: _ERR,
            429: _ERR,
        },
    ),
)
class CommandeListCreateView(generics.ListCreateAPIView):
    permission_classes: ClassVar[list] = [EstClient]

    def get_queryset(self):
        # Filtrage par propriétaire systématique (API1 BOLA, T11).
        return Commande.objects.du_client(self.request.user).select_related("offre")

    def get_serializer_class(self):
        if self.request.method == "POST":
            return CommandeCreationSerializer
        return CommandeSerializer

    def get_throttles(self):
        throttles = super().get_throttles()
        if self.request.method == "POST":
            throttles.append(CreationCommandeThrottle())
        return throttles


@extend_schema_view(
    get=extend_schema(responses={200: CommandeSerializer, **_ERREURS_LECTURE})
)
class CommandeDetailView(Introuvable404Mixin, generics.RetrieveAPIView):
    permission_classes: ClassVar[list] = [EstClient]
    serializer_class = CommandeSerializer

    def get_queryset(self):
        return Commande.objects.du_client(self.request.user).select_related("offre")
