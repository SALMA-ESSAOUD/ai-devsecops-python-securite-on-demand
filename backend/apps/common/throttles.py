"""Limitation de débit spécifique aux modules P3 (API4, API6)."""

from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class CatalogueAnonThrottle(AnonRateThrottle):
    """Consultation publique du catalogue : assez large pour la navigation,
    assez stricte pour limiter le moissonnage automatisé."""

    scope = "catalogue_anon"
    rate = "120/min"


class CreationCommandeThrottle(UserRateThrottle):
    """Création de commandes : flux métier sensible (API6, risque R3)."""

    scope = "creation_commande"
    rate = "10/hour"
