"""Permissions communes aux modules P3 (ENF-S03 : refus par défaut)."""

from rest_framework.permissions import BasePermission

from apps.accounts.models import Role


class EstClient(BasePermission):
    """Réservé aux clients actifs. Un administrateur ne passe pas de
    commande (séparation des rôles : celui qui livre ne commande pas)."""

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role == Role.CLIENT
        )


class EstAdministrateur(BasePermission):
    """Réservé aux administrateurs actifs (contrôle par fonction, API5).

    Vérifie aussi ``is_active`` sans dépendre du seul contrôle fait par
    l'authentification JWT (défense en profondeur)."""

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role == Role.ADMIN
        )
