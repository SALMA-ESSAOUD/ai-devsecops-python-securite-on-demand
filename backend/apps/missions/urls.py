from django.urls import path

from .views import CommandeDetailView, CommandeListCreateView
from .views_admin import (
    CommandeAdminDetailView,
    CommandeAdminListView,
    CommandeTransitionView,
)

urlpatterns = [
    path("", CommandeListCreateView.as_view(), name="commande-list"),
    path("<uuid:pk>/", CommandeDetailView.as_view(), name="commande-detail"),
    path("admin/", CommandeAdminListView.as_view(), name="commande-admin-list"),
    path(
        "admin/<uuid:pk>/",
        CommandeAdminDetailView.as_view(),
        name="commande-admin-detail",
    ),
    path(
        "admin/<uuid:pk>/transition/",
        CommandeTransitionView.as_view(),
        name="commande-admin-transition",
    ),
]
