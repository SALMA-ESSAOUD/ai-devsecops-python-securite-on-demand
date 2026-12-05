from django.urls import path

from apps.payments.views import (
    CreatePaymentIntentView,
    RecuDetailView,
    RecuListView,
    StripeWebhookView,
)

urlpatterns = [
    path(
        "create-payment-intent/",
        CreatePaymentIntentView.as_view(),
        name="create-payment-intent",
    ),
    path("webhook/", StripeWebhookView.as_view(), name="stripe-webhook"),
    path("recus/", RecuListView.as_view(), name="recu-list"),
    path("recus/<uuid:id>/", RecuDetailView.as_view(), name="recu-detail"),
]
