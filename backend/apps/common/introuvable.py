"""
Réponse 404 générique.

Par défaut, ``get_object_or_404`` produit « No Commande matches the given
query. » : le message révèle le nom interne du modèle. Ces aides renvoient à
la place la 404 standard de DRF (« Non trouvé. »), identique pour un objet
inexistant, un objet d'un autre client ou un identifiant mal formé.
"""

from django.http import Http404
from rest_framework.exceptions import NotFound
from rest_framework.generics import get_object_or_404


def objet_ou_404(queryset, **filtres):
    """Comme ``get_object_or_404``, avec un message qui ne nomme pas le modèle."""
    try:
        return get_object_or_404(queryset, **filtres)
    except Http404 as exc:
        raise NotFound() from exc


class Introuvable404Mixin:
    """Pour les vues génériques DRF : ``get_object`` lève une 404 générique."""

    def get_object(self):
        try:
            return super().get_object()
        except Http404 as exc:
            raise NotFound() from exc
