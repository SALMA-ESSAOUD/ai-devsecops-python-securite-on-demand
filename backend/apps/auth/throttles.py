"""
Throttle strict pour les tentatives de connexion.

5 tentatives par fenêtre de 15 minutes par adresse IP (ENF-S02).
En cas de dépassement, Django REST Framework répond 429 Too Many Requests.
"""
from rest_framework.throttling import AnonRateThrottle


class LoginRateThrottle(AnonRateThrottle):
    scope = "login"
