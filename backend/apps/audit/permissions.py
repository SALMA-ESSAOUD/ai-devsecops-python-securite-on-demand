"""Permission réservée aux administrateurs de la plateforme."""
from rest_framework.permissions import BasePermission

from apps.accounts.models import Role


class IsAdmin(BasePermission):
    """Accorde l'accès uniquement aux utilisateurs avec le rôle admin."""

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == Role.ADMIN
        )
