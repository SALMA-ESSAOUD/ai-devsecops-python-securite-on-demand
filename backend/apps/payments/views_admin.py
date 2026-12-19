"""
Remboursement d'une commande par un administrateur (TP2, partie 2).

  POST /api/payments/admin/commandes/<uuid>/remboursement/  {"motif": "..."}

Règles :
- réservé aux administrateurs actifs (EstAdministrateur, refus par défaut) ;
- remboursement intégral, au plus un par commande (verrou + OneToOne) : une
  seconde demande renvoie 409 ;
- chaque demande, acceptée ou refusée, est inscrite au journal d'audit ;
- panne ou refus de Hyperswitch : 503, la demande pourra être retentée.
"""
from typing import ClassVar

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.introuvable import objet_ou_404
from apps.common.permissions import EstAdministrateur
from apps.missions.models import Commande
from apps.payments import hyperswitch_client
from apps.payments.serializers import (
    DemandeRemboursementSerializer,
    RemboursementSerializer,
)
from apps.payments.services import RemboursementImpossible, demander_remboursement


class RemboursementAdminView(APIView):
    permission_classes: ClassVar[list] = [EstAdministrateur]

    def post(self, request, commande_id):
        commande = objet_ou_404(Commande.objects.all(), pk=commande_id)
        serializer = DemandeRemboursementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            remboursement = demander_remboursement(
                commande_id=commande.pk,
                admin=request.user,
                motif=serializer.validated_data["motif"],
                request=request,
            )
        except RemboursementImpossible as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except hyperswitch_client.HyperswitchError:
            return Response(
                {"detail": "Le service de paiement a refusé ou n'a pas répondu."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            RemboursementSerializer(remboursement).data,
            status=status.HTTP_201_CREATED,
        )
