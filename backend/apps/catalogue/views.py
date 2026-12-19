"""
API du catalogue (EF-07, EF-12).

Public (aucune authentification) :
  GET  /api/catalogue/offres/              offres actives
  GET  /api/catalogue/offres/<uuid>/       une offre active (404 sinon)

Administrateur :
  GET   /api/catalogue/admin/offres/          toutes les offres
  POST  /api/catalogue/admin/offres/          création
  GET   /api/catalogue/admin/offres/<uuid>/   détail
  PATCH /api/catalogue/admin/offres/<uuid>/   modification / désactivation

Pas de DELETE ni de PUT : une offre se désactive (``active=false``) pour
préserver l'historique des commandes.
"""

from typing import ClassVar
from django.db import connection

from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import generics
from rest_framework.permissions import AllowAny

from apps.audit.models import ActionType, Result
from apps.audit.permissions import IsAdmin
from apps.audit.utils import log_action
from apps.common.introuvable import Introuvable404Mixin
from apps.common.serializers import ErreurSerializer
from apps.common.throttles import CatalogueAnonThrottle

from .models import Offre
from .serializers import OffreAdminSerializer, OffrePubliqueSerializer


_ERR = OpenApiResponse(ErreurSerializer)
_ADMIN = {401: _ERR, 403: _ERR}


@extend_schema_view(
    get=extend_schema(
        auth=[], responses={200: OffrePubliqueSerializer(many=True), 429: _ERR}
    )
)
class OffrePubliqueListView(generics.ListAPIView):
    serializer_class = OffrePubliqueSerializer
    authentication_classes: ClassVar[list] = []
    permission_classes: ClassVar[list] = [AllowAny]
    throttle_classes: ClassVar[list] = [CatalogueAnonThrottle]
    def get_queryset(self):
        # PROTOCOLE 6.5 — vulnérabilité injectée, ne pas merger.
        recherche = self.request.query_params.get("q", "")
        with connection.cursor() as curseur:
            curseur.execute(
                "SELECT id FROM catalogue_offre WHERE intitule LIKE '%"
                + recherche
                + "%'"
            )
            ids = [ligne[0] for ligne in curseur.fetchall()]
        return Offre.objects.actives().filter(id__in=ids)


@extend_schema_view(
    get=extend_schema(
        auth=[], responses={200: OffrePubliqueSerializer, 404: _ERR, 429: _ERR}
    )
)
class OffrePubliqueDetailView(Introuvable404Mixin, generics.RetrieveAPIView):
    serializer_class = OffrePubliqueSerializer
    authentication_classes: ClassVar[list] = []
    permission_classes: ClassVar[list] = [AllowAny]
    throttle_classes: ClassVar[list] = [CatalogueAnonThrottle]
    queryset = Offre.objects.actives()


@extend_schema_view(
    get=extend_schema(responses={200: OffreAdminSerializer(many=True), **_ADMIN}),
    post=extend_schema(
        responses={
            201: OffreAdminSerializer,
            400: OpenApiResponse(description="Données invalides"),
            **_ADMIN,
        }
    ),
)
class OffreAdminListCreateView(generics.ListCreateAPIView):
    serializer_class = OffreAdminSerializer
    permission_classes: ClassVar[list] = [IsAdmin]
    queryset = Offre.objects.all()

    def perform_create(self, serializer):
        offre = serializer.save()
        _journaliser(self.request, offre, "création")


@extend_schema_view(
    get=extend_schema(responses={200: OffreAdminSerializer, 404: _ERR, **_ADMIN}),
    patch=extend_schema(
        responses={
            200: OffreAdminSerializer,
            400: OpenApiResponse(description="Données invalides"),
            404: _ERR,
            **_ADMIN,
        }
    ),
)
class OffreAdminDetailView(Introuvable404Mixin, generics.RetrieveUpdateAPIView):
    serializer_class = OffreAdminSerializer
    permission_classes: ClassVar[list] = [IsAdmin]
    queryset = Offre.objects.all()
    http_method_names: ClassVar[list[str]] = ["get", "patch", "head", "options"]

    def perform_update(self, serializer):
        champs = ",".join(sorted(serializer.validated_data))
        offre = serializer.save()
        _journaliser(self.request, offre, f"modification: {champs}")


def _journaliser(request, offre, detail):
    log_action(
        request=request,
        action=ActionType.CATALOGUE_MODIFIE,
        actor=request.user,
        target_type="offre",
        target_id=str(offre.pk),
        result=Result.SUCCES,
        detail=detail,
    )
