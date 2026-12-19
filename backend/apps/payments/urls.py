from django.urls import path

from apps.payments.views import (
    CreatePaymentIntentView,
    HyperswitchWebhookView,
    RecuDetailView,
    RecuListView,
)
from apps.payments.views_admin import RemboursementAdminView

urlpatterns = [
    path(
        "create-payment-intent/",
        CreatePaymentIntentView.as_view(),
        name="create-payment-intent",
    ),
    path("webhook/", HyperswitchWebhookView.as_view(), name="hyperswitch-webhook"),
    path("recus/", RecuListView.as_view(), name="recu-list"),
    path("recus/<uuid:id>/", RecuDetailView.as_view(), name="recu-detail"),
    path(
        "admin/commandes/<uuid:commande_id>/remboursement/",
        RemboursementAdminView.as_view(),
        name="remboursement-admin",
    ),
]
