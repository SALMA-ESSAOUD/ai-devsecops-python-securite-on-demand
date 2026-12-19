"""
API des rapports (EF-10, EF-11).

Administrateur :
  POST /api/rapports/admin/commandes/<uuid>/   multipart, champ « fichier »
       dépôt du PDF ; la commande passe à « livrée » (409 si mission non en
       cours ou rapport déjà déposé)
  GET  /api/rapports/admin/commandes/<uuid>/   métadonnées du rapport
  GET  /api/rapports/admin/commandes/<uuid>/fichier/   PDF déchiffré
       (contrôle d'intégrité, journal d'audit, débit limité)

Client (propriétaire de la commande uniquement, 404 sinon) :
  GET  /api/rapports/commandes/<uuid>/         métadonnées du rapport
  POST /api/rapports/commandes/<uuid>/lien/    lien signé, 5 min, usage unique
  GET  /api/rapports/telecharger/<jeton>/      téléchargement (JWT du même
       client exigé en plus du jeton : un lien divulgué seul est inutile)
"""

import logging
from typing import ClassVar

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import ActionType, Result
from apps.audit.utils import log_action
from apps.common.introuvable import objet_ou_404
from apps.common.permissions import EstAdministrateur, EstClient
from apps.common.serializers import ErreurSerializer
from apps.common.throttles_rapports import (
    LienRapportThrottle,
    TelechargementRapportThrottle,
)
from apps.missions.models import Commande, EtatCommande

from .models import JetonInvalide, JetonTelechargement, Rapport
from .serializers import LienTelechargementSerializer, RapportSerializer
from .services import DepotImpossible, RapportCorrompu, deposer_rapport, lire_rapport

logger = logging.getLogger(__name__)
_ERR = OpenApiResponse(ErreurSerializer)
_ETATS_TELECHARGEABLES = (EtatCommande.LIVREE, EtatCommande.CLOTUREE)


class RapportAdminView(APIView):
    permission_classes: ClassVar[list] = [EstAdministrateur]
    parser_classes: ClassVar[list] = [MultiPartParser]

    @extend_schema(responses={200: RapportSerializer, 401: _ERR, 403: _ERR, 404: _ERR})
    def get(self, request, commande_id):
        rapport = objet_ou_404(Rapport.objects.all(), commande_id=commande_id)
        return Response(RapportSerializer(rapport).data)

    @extend_schema(
        request={
            "multipart/form-data": {
                "type": "object",
                "properties": {"fichier": {"type": "string", "format": "binary"}},
                "required": ["fichier"],
            }
        },
        responses={
            201: RapportSerializer,
            400: OpenApiResponse(description="Fichier invalide"),
            401: _ERR,
            403: _ERR,
            404: _ERR,
            409: _ERR,
        },
    )
    def post(self, request, commande_id):
        inconnus = sorted(set(request.data.keys()) - {"fichier"})
        if inconnus:
            raise ValidationError({c: ["Champ non autorisé."] for c in inconnus})
        fichiers = request.FILES.getlist("fichier")
        if len(fichiers) != 1:
            raise ValidationError({"fichier": ["Un seul fichier PDF est attendu."]})
        try:
            rapport = deposer_rapport(
                commande_id=commande_id,
                fichier=fichiers[0],
                acteur=request.user,
                request=request,
            )
        except Commande.DoesNotExist as exc:
            raise NotFound() from exc
        except DepotImpossible as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except DjangoValidationError as exc:
            raise ValidationError({"fichier": exc.messages}) from exc
        return Response(RapportSerializer(rapport).data, status=status.HTTP_201_CREATED)


def _rapport_du_client(request, commande_id) -> Rapport:
    # Filtrage par propriétaire : la commande d'un autre client donne
    # exactement la même réponse qu'une commande inexistante (API1, CA-02).
    # PROTOCOLE 6.5 — vulnérabilité injectée, ne pas merger.
    return objet_ou_404(
        Rapport.objects.all().select_related("commande"),
        commande_id=commande_id,
    )


class RapportClientView(APIView):
    permission_classes: ClassVar[list] = [EstClient]

    @extend_schema(responses={200: RapportSerializer, 401: _ERR, 403: _ERR, 404: _ERR})
    def get(self, request, commande_id):
        return Response(
            RapportSerializer(_rapport_du_client(request, commande_id)).data
        )


class LienTelechargementView(APIView):
    permission_classes: ClassVar[list] = [EstClient]
    throttle_classes: ClassVar[list] = [LienRapportThrottle]

    @extend_schema(
        request=None,
        responses={
            201: LienTelechargementSerializer,
            401: _ERR,
            403: _ERR,
            404: _ERR,
            429: _ERR,
        },
    )
    def post(self, request, commande_id):
        rapport = _rapport_du_client(request, commande_id)
        if rapport.commande.etat not in _ETATS_TELECHARGEABLES:
            raise NotFound()
        jeton, objet = JetonTelechargement.objects.emettre(
            rapport=rapport, utilisateur=request.user
        )
        return Response(
            {
                "url": f"/api/rapports/telecharger/{jeton}/",
                "expire_le": objet.expire_le,
            },
            status=status.HTTP_201_CREATED,
            headers={"Cache-Control": "no-store"},
        )


class TelechargementView(APIView):
    permission_classes: ClassVar[list] = [EstClient]
    throttle_classes: ClassVar[list] = [TelechargementRapportThrottle]

    @extend_schema(
        responses={
            (200, "application/pdf"): OpenApiTypes.BINARY,
            401: _ERR,
            403: _ERR,
            404: _ERR,
            429: _ERR,
        }
    )
    def get(self, request, jeton):
        try:
            rapport = JetonTelechargement.objects.consommer(
                jeton=jeton, utilisateur=request.user
            )
        except JetonInvalide as exc:
            log_action(
                request=request,
                action=ActionType.RAPPORT_TELECHARGE,
                actor=request.user,
                target_type="jeton",
                result=Result.ECHEC,
                detail="jeton invalide, expiré, déjà utilisé ou d'un autre compte",
            )
            raise NotFound() from exc

        # Re-vérification au moment du téléchargement (le jeton a pu être
        # émis avant un changement de propriétaire ou d'état).
        commande = rapport.commande
        if (
            commande.client_id != request.user.pk
            or commande.etat not in _ETATS_TELECHARGEABLES
        ):
            raise NotFound()

        return _servir_rapport(request, rapport)


class RapportAdminFichierView(APIView):
    """Téléchargement du rapport par l'administrateur (relecture, support).

    Pas de jeton à usage unique : l'administrateur est déjà authentifié avec
    un rôle vérifié à chaque requête ; chaque lecture est journalisée.
    """

    permission_classes: ClassVar[list] = [EstAdministrateur]
    throttle_classes: ClassVar[list] = [TelechargementRapportThrottle]

    @extend_schema(
        responses={
            (200, "application/pdf"): OpenApiTypes.BINARY,
            401: _ERR,
            403: _ERR,
            404: _ERR,
            429: _ERR,
        }
    )
    def get(self, request, commande_id):
        rapport = objet_ou_404(
            Rapport.objects.select_related("commande"), commande_id=commande_id
        )
        return _servir_rapport(request, rapport, detail="administrateur")


def _servir_rapport(request, rapport, detail=""):
    """Déchiffre, vérifie l'intégrité et renvoie le PDF en pièce jointe."""
    try:
        contenu = lire_rapport(rapport)
    except RapportCorrompu:
        logger.error("Intégrité du rapport %s compromise.", rapport.pk)
        log_action(
            request=request,
            action=ActionType.RAPPORT_TELECHARGE,
            actor=request.user,
            target_type="rapport",
            target_id=str(rapport.pk),
            result=Result.ECHEC,
            detail="contrôle d'intégrité échoué",
        )
        return Response(
            {"detail": "Une erreur interne s'est produite."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    log_action(
        request=request,
        action=ActionType.RAPPORT_TELECHARGE,
        actor=request.user,
        target_type="rapport",
        target_id=str(rapport.pk),
        result=Result.SUCCES,
        detail=detail,
    )
    reponse = HttpResponse(contenu, content_type="application/pdf")
    reponse["Content-Disposition"] = (
        f'attachment; filename="{rapport.nom_telechargement}"'
    )
    reponse["Content-Length"] = str(len(contenu))
    reponse["X-Content-Type-Options"] = "nosniff"
    reponse["Cache-Control"] = "no-store, private"
    reponse["Content-Security-Policy"] = "default-src 'none'; sandbox"
    reponse["Referrer-Policy"] = "no-referrer"
    return reponse
