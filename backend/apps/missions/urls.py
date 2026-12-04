from django.urls import path

from .views import CommandeDetailView, CommandeListCreateView

urlpatterns = [
    path("", CommandeListCreateView.as_view(), name="commande-list"),
    path("<uuid:pk>/", CommandeDetailView.as_view(), name="commande-detail"),
]
