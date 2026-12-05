from django.urls import path

from .views import (
    OffreAdminDetailView,
    OffreAdminListCreateView,
    OffrePubliqueDetailView,
    OffrePubliqueListView,
)

urlpatterns = [
    path("offres/", OffrePubliqueListView.as_view(), name="offre-list"),
    path("offres/<uuid:pk>/", OffrePubliqueDetailView.as_view(), name="offre-detail"),
    path(
        "admin/offres/",
        OffreAdminListCreateView.as_view(),
        name="offre-admin-list",
    ),
    path(
        "admin/offres/<uuid:pk>/",
        OffreAdminDetailView.as_view(),
        name="offre-admin-detail",
    ),
]
