"""
Vues du journal d'audit (tâche 2.2).

GET /api/audit/        — liste paginée, admin uniquement (EF-19)
GET /api/audit/?action=connexion  — filtre par type d'action
GET /api/audit/?result=echec      — filtre par résultat
"""
from typing import ClassVar

from rest_framework.generics import ListAPIView

from .models import AuditLog
from .permissions import IsAdmin
from .serializers import AuditLogSerializer


class AuditLogListView(ListAPIView):
    """
    Lecture seule du journal d'audit.
    Accès réservé au rôle admin (ENF-S03 — contrôle par fonction).
    Pagination : 50 entrées par page (héritée du DEFAULT_PAGINATION_CLASS).
    """

    serializer_class = AuditLogSerializer
    permission_classes: ClassVar[list] = [IsAdmin]

    def get_queryset(self):
        qs = AuditLog.objects.select_related("actor").all()
        action = self.request.query_params.get("action")
        result = self.request.query_params.get("result")
        if action:
            qs = qs.filter(action=action)
        if result:
            qs = qs.filter(result=result)
        return qs
