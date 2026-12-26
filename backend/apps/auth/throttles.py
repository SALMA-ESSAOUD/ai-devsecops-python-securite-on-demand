"""
Throttle strict pour les tentatives de connexion.

Fenêtre de 15 minutes, 5 tentatives maximum par adresse IP (ENF-S02).
DRF ne supporte pas "15min" nativement : on surcharge get_cache_key
et parse_rate pour obtenir une fenêtre de 900 secondes (15 x 60).
"""
from rest_framework.throttling import SimpleRateThrottle


class LoginRateThrottle(SimpleRateThrottle):
    scope = "login"
    # 5 requêtes par fenêtre de 15 minutes (900 secondes)
    rate = "5/900s"

    def parse_rate(self, rate):
        """
        Surcharge pour accepter le format '<n>/<secondes>s'.
        Exemple : "5/900s" → 5 requêtes sur 900 secondes.
        """
        if rate is None:
            return (None, None)
        num, period = rate.split("/")
        num_requests = int(num)
        # period peut être "900s" (secondes explicites) ou "m", "h", "d"
        if period.endswith("s") and period[:-1].isdigit():
            duration = int(period[:-1])
        else:
            duration = {"s": 1, "m": 60, "h": 3600, "d": 86400}[period[0]]
        return (num_requests, duration)

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class ChangementEmailThrottle(LoginRateThrottle):
    """Par compte : l'API ne doit pas servir à inonder l'adresse d'un tiers."""

    scope = "changement_email"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}
