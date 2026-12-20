"""Permissions communes aux modules P3 (ENF-S03 : refus par défaut)."""

from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.permissions import BasePermission

from apps.accounts.models import Role

MESSAGE_MFA_ADMIN = (
    "L'authentification à deux facteurs est obligatoire pour les "
    "administrateurs. Activez-la depuis la page MFA."
)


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
    """Réservé aux administrateurs actifs ayant activé la MFA (API5, T25).

    Vérifie aussi ``is_active`` sans dépendre du seul contrôle fait par
    l'authentification JWT (défense en profondeur).

    MFA obligatoire côté serveur : un administrateur sans appareil TOTP
    confirmé reçoit des jetons à la connexion (pour pouvoir configurer sa
    MFA), mais aucune fonction d'administration ne lui est ouverte. Sans ce
    contrôle, le renvoi vers /mfa n'était appliqué que par l'interface et un
    mot de passe volé suffisait pour appeler l'API admin directement."""

    def has_permission(self, request, view):
        user = request.user
        est_admin = bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role == Role.ADMIN
        )
        if not est_admin:
            return False
        if not TOTPDevice.objects.filter(user=user, confirmed=True).exists():
            self.message = MESSAGE_MFA_ADMIN
            return False
        return True
