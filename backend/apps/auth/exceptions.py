"""
Gestionnaire d'exceptions sécurisé (ENF-S05).

Aucune trace technique (stack trace, nom de champ interne, type d'erreur Django)
n'est renvoyée au client. Les détails sont réservés aux journaux serveur.
"""
from rest_framework.views import exception_handler


def secure_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None and response.status_code == 500:
        response.data = {"detail": "Une erreur interne s'est produite."}
    return response
