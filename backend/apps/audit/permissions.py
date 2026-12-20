"""Permission réservée aux administrateurs de la plateforme."""

from apps.common.permissions import EstAdministrateur


class IsAdmin(EstAdministrateur):
    """Accorde l'accès uniquement aux administrateurs actifs ayant activé la
    MFA. Alias historique de ``EstAdministrateur`` : une seule règle pour
    toutes les fonctions d'administration (audit, tableau de bord, catalogue,
    missions, rapports, remboursements)."""
