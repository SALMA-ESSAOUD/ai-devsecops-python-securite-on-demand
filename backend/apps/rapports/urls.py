from django.urls import path, re_path

from .views import (
    LienTelechargementView,
    RapportAdminFichierView,
    RapportAdminView,
    RapportClientView,
    TelechargementView,
)

urlpatterns = [
    path(
        "admin/commandes/<uuid:commande_id>/",
        RapportAdminView.as_view(),
        name="rapport-admin",
    ),
    path(
        "admin/commandes/<uuid:commande_id>/fichier/",
        RapportAdminFichierView.as_view(),
        name="rapport-admin-fichier",
    ),
    path(
        "commandes/<uuid:commande_id>/",
        RapportClientView.as_view(),
        name="rapport-client",
    ),
    path(
        "commandes/<uuid:commande_id>/lien/",
        LienTelechargementView.as_view(),
        name="rapport-lien",
    ),
    # Jeton base64url uniquement (token_urlsafe(32) = 43 caractères).
    re_path(
        r"^telecharger/(?P<jeton>[A-Za-z0-9_-]{20,128})/$",
        TelechargementView.as_view(),
        name="rapport-telechargement",
    ),
]
