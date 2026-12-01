"""
Endpoint tableau de bord administrateur (EF-20).

GET /api/audit/dashboard/

Retourne :
  - les 10 dernières entrées du journal d'audit
  - le nombre total d'entrées par type d'action (dernières 24h)
  - le nombre d'échecs d'authentification (dernières 24h)
  - le nombre de paiements confirmés / échoués (dernières 24h)

Accès réservé au rôle admin (IsAdmin).
"""
from datetime import timedelta
from typing import ClassVar

from django.db.models import Count
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ActionType, AuditLog, Result
from .permissions import IsAdmin
from .serializers import AuditLogSerializer


class DashboardView(APIView):
    """Vue synthétique pour l'administrateur."""

    permission_classes: ClassVar[list] = [IsAdmin]

    def get(self, request):
        since_24h = timezone.now() - timedelta(hours=24)

        # 10 dernières entrées
        recents = AuditLog.objects.select_related("actor").order_by(
            "-created_at"
        )[:10]

        # Compteurs par action sur 24h
        compteurs = (
            AuditLog.objects.filter(created_at__gte=since_24h)
            .values("action")
            .annotate(total=Count("id"))
            .order_by("-total")
        )

        # Alertes de sécurité : échecs d'authentification sur 24h
        echecs_auth = AuditLog.objects.filter(
            created_at__gte=since_24h,
            action=ActionType.ECHEC_CONNEXION,
            result=Result.ECHEC,
        ).count()

        # Paiements sur 24h
        paiements_confirmes = AuditLog.objects.filter(
            created_at__gte=since_24h,
            action=ActionType.PAIEMENT_CONFIRME,
            result=Result.SUCCES,
        ).count()

        paiements_echecs = AuditLog.objects.filter(
            created_at__gte=since_24h,
            action=ActionType.PAIEMENT_ECHEC,
        ).count()

        return Response(
            {
                "periode": "24h",
                "alertes": {
                    "echecs_authentification": echecs_auth,
                    "paiements_confirmes": paiements_confirmes,
                    "paiements_echecs": paiements_echecs,
                },
                "compteurs_actions": list(compteurs),
                "journal_recent": AuditLogSerializer(
                    recents, many=True
                ).data,
            }
        )
