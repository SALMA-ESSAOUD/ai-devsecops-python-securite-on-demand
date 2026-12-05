"""Limitation de débit des liens de téléchargement de rapports (API4)."""

from rest_framework.throttling import UserRateThrottle


class LienRapportThrottle(UserRateThrottle):
    scope = "lien_rapport"
    rate = "30/hour"


class TelechargementRapportThrottle(UserRateThrottle):
    scope = "telechargement_rapport"
    rate = "30/hour"
