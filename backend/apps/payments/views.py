"""
Vues API pour la création de PaymentIntent et le traitement du webhook Stripe
(tâche 2.4).
"""
import logging
from typing import ClassVar

import stripe
from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.missions.models import Commande, EtatCommande
from apps.payments import stripe_client as _stripe_client
from apps.payments.models import Recu, record_stripe_event
from apps.payments.serializers import CreatePaymentIntentSerializer, RecuSerializer
from apps.payments.services import mark_commande_paid

logger = logging.getLogger(__name__)


class CreatePaymentIntentView(APIView):
    permission_classes: ClassVar[list] = [IsAuthenticated]

    def post(self, request):
        serializer = CreatePaymentIntentSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        commande_id = serializer.validated_data["commande_id"]
        commande = get_object_or_404(
            Commande.objects.du_client(request.user), pk=commande_id
        )

        if commande.etat != EtatCommande.EN_ATTENTE_PAIEMENT:
            return Response(
                {"detail": "Cette commande ne peut pas être payée."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            pi = stripe.PaymentIntent.create(
                amount=commande.montant_centimes,
                currency=commande.devise.lower(),
                metadata={"commande_id": str(commande.id)},
            )
        except stripe.error.StripeError as exc:
            # Le détail Stripe (code, identifiants, message) reste dans les
            # journaux serveur : le client reçoit un message générique (ENF-S05).
            logger.warning("Stripe error PaymentIntent creation: %s", exc)
            return Response(
                {"detail": "Le service de paiement est momentanément indisponible."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {
                "client_secret": pi.client_secret,
                "payment_intent_id": pi.id,
            },
            status=status.HTTP_201_CREATED,
        )


class StripeWebhookView(APIView):
    permission_classes: ClassVar[list] = [AllowAny]
    authentication_classes: ClassVar[list] = []

    def post(self, request):
        payload = request.body
        sig_header = request.META.get("HTTP_STRIPE_SIGNATURE", "")

        try:
            event = stripe.Webhook.construct_event(
                payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
            )
        except stripe.error.SignatureVerificationError:
            return Response(
                {"detail": "Signature invalide."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except ValueError:
            return Response(
                {"detail": "Payload invalide."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not record_stripe_event(event.id, event.type):
            return Response({"status": "already_processed"}, status=status.HTTP_200_OK)

        if event.type == "payment_intent.succeeded":
            metadata = event.data.object.metadata
            # Depuis stripe 13, StripeObject n'est plus un dict : pas de .get().
            commande_id = metadata["commande_id"] if "commande_id" in metadata else ""
            payment_intent = event.data.object
            mark_commande_paid(
                commande_id,
                payment_intent_id=payment_intent.id,  # pi_... du PaymentIntent
                montant_recu=getattr(payment_intent, "amount_received", None),
                devise_recue=getattr(payment_intent, "currency", None),
            )
        elif event.type == "payment_intent.payment_failed":
            logger.warning(
                "PaymentIntent failed: %s", event.data.object.id
            )

        return Response({"status": "ok"}, status=status.HTTP_200_OK)


class RecuPagination(PageNumberPagination):
    page_size = 20


class RecuListView(ListAPIView):
    permission_classes: ClassVar[list] = [IsAuthenticated]
    serializer_class = RecuSerializer
    pagination_class = RecuPagination

    def get_queryset(self):
        return Recu.objects.filter(user=self.request.user)


class RecuDetailView(RetrieveAPIView):
    permission_classes: ClassVar[list] = [IsAuthenticated]
    serializer_class = RecuSerializer
    lookup_field = "id"

    def get_queryset(self):
        return Recu.objects.filter(user=self.request.user)
