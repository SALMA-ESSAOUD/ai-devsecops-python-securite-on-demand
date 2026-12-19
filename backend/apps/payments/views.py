"""
Vues API du paiement par l'orchestrateur Hyperswitch (TP2).

  POST /api/payments/create-payment-intent/  crée le paiement, renvoie le
                                             client_secret au SDK du navigateur
  POST /api/payments/webhook/                notifications signées de Hyperswitch
  GET  /api/payments/recus/[<uuid>/]         reçus du client connecté

Le numéro de carte ne passe jamais par ce serveur : il est saisi dans
l'iframe du SDK Hyperswitch (périmètre PCI DSS réduit, SAQ A).
"""
import json
import logging
from typing import ClassVar

from rest_framework import status
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.audit.models import ActionType, Result
from apps.audit.utils import log_action
from apps.common.introuvable import Introuvable404Mixin, objet_ou_404
from apps.missions.models import Commande, EtatCommande
from apps.payments import antifraude, hyperswitch_client
from apps.payments.metrics import paiement_antifraude_total
from apps.payments.models import Recu, record_payment_event
from apps.payments.serializers import CreatePaymentIntentSerializer, RecuSerializer
from apps.payments.services import (
    client_de_la_commande,
    maj_remboursement_depuis_webhook,
    mark_commande_paid,
    paiement_confirme_par_api,
)
from apps.payments.signature import InvalidWebhookSignature, verify_webhook_signature

logger = logging.getLogger(__name__)

EVENEMENT_PAIEMENT_REUSSI = "payment_succeeded"
EVENEMENT_PAIEMENT_ECHOUE = "payment_failed"
MESSAGE_ANTIFRAUDE = (
    "Trop de tentatives de paiement. Réessayez plus tard ou contactez le support."
)


class CreatePaymentIntentView(APIView):
    permission_classes: ClassVar[list] = [IsAuthenticated]

    def post(self, request):
        serializer = CreatePaymentIntentSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        commande_id = serializer.validated_data["commande_id"]
        commande = objet_ou_404(
            Commande.objects.du_client(request.user), pk=commande_id
        )

        if commande.etat != EtatCommande.EN_ATTENTE_PAIEMENT:
            return Response(
                {"detail": "Cette commande ne peut pas être payée."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        refus = antifraude.raison_du_refus(request.user)
        if refus:
            raison, attente = refus
            paiement_antifraude_total.labels(raison=raison).inc()
            log_action(
                request=request,
                action=ActionType.PAIEMENT_INITIE,
                actor=request.user,
                target_type="commande",
                target_id=str(commande.id),
                result=Result.ECHEC,
                detail=f"anti-fraude : {raison}",
            )
            # Même message dans les deux cas : ne pas indiquer au fraudeur
            # quelle limite il a atteinte.
            return Response(
                {"detail": MESSAGE_ANTIFRAUDE},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(int(attente.total_seconds()))},
            )

        try:
            paiement = hyperswitch_client.creer_paiement(
                # PROTOCOLE 6.5 — vulnérabilité injectée, ne pas merger.
                montant_centimes=serializer.validated_data.get(
                    "montant_centimes", commande.montant_centimes
                ),
                devise=commande.devise,
                commande_id=str(commande.id),
            )
        except hyperswitch_client.HyperswitchError as exc:
            logger.warning("Création du paiement impossible : %s", exc)
            return Response(
                {"detail": "Le service de paiement est indisponible."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        client_secret = paiement.get("client_secret")
        payment_id = paiement.get("payment_id")
        if not client_secret or not payment_id:
            return Response(
                {"detail": "Le service de paiement est indisponible."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        log_action(
            request=request,
            action=ActionType.PAIEMENT_INITIE,
            actor=request.user,
            target_type="commande",
            target_id=str(commande.id),
            result=Result.SUCCES,
            detail=f"Hyperswitch {payment_id}",
        )
        return Response(
            {"client_secret": client_secret, "payment_id": payment_id},
            status=status.HTTP_201_CREATED,
        )


def _lire_evenement(payload: bytes) -> dict | None:
    """Décode le corps du webhook ; None si la structure est inattendue."""
    try:
        evenement = json.loads(payload)
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(evenement, dict):
        return None
    contenu = evenement.get("content")
    if (
        not isinstance(evenement.get("event_id"), str)
        or not isinstance(evenement.get("event_type"), str)
        or not isinstance(contenu, dict)
        or not isinstance(contenu.get("object"), dict)
    ):
        return None
    return evenement


class WebhookThrottle(AnonRateThrottle):
    """Limite propre au webhook, par adresse IP (T13).

    Les limites globales (100 requêtes anonymes par jour) auraient bloqué les
    vrais webhooks de Hyperswitch, qui arrivent tous de la même adresse, dès
    une centaine de paiements dans la journée : les commandes seraient restées
    « en attente » alors que le client avait payé. Cette limite reste très
    au-dessus d'un trafic normal, mais coupe un flood de faux webhooks.
    """

    scope = "paiement_webhook"
    rate = "300/minute"


class HyperswitchWebhookView(APIView):
    """Reçoit les webhooks de Hyperswitch (TP2, partie 5).

    1. Signature HMAC-SHA512 vérifiée sur le corps brut (sinon 400).
    2. Pour un paiement réussi, le paiement est relu par l'API : seul ce
       statut fait foi (sinon un webhook signé avec une clé volée suffirait).
    3. Anti-rejeu : chaque event_id n'est traité qu'une fois.
    Une erreur de l'API renvoie 503 : Hyperswitch renverra le webhook plus tard.
    """

    permission_classes: ClassVar[list] = [AllowAny]
    authentication_classes: ClassVar[list] = []
    throttle_classes: ClassVar[list] = [WebhookThrottle]

    def post(self, request):
        payload = request.body
        signature = request.META.get("HTTP_X_WEBHOOK_SIGNATURE_512", "")

        try:
            verify_webhook_signature(payload, signature)
        except InvalidWebhookSignature as exc:
            logger.warning("Webhook refusé : %s", exc)
            # Webhook forgé ou secret erroné : journalisé et compté pour
            # l'alerte « anomalie de paiement » (supervision, P1, T17).
            log_action(
                request=request,
                action=ActionType.PAIEMENT_ECHEC,
                target_type="webhook",
                result=Result.ECHEC,
                detail="signature webhook invalide",
            )
            return Response(
                {"detail": "Signature invalide."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        evenement = _lire_evenement(payload)
        if evenement is None:
            return Response(
                {"detail": "Payload invalide."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        event_id = evenement["event_id"]
        event_type = evenement["event_type"]
        objet = evenement["content"]["object"]

        if event_type == EVENEMENT_PAIEMENT_REUSSI:
            return self._paiement_reussi(event_id, event_type, objet)

        if event_type.startswith("refund_"):
            # Statut relu par l'API avant d'enregistrer l'événement : en cas
            # de panne (503), le renvoi de Hyperswitch sera traité.
            try:
                maj_remboursement_depuis_webhook(objet)
            except hyperswitch_client.HyperswitchError:
                return Response(
                    {"detail": "Vérification du remboursement impossible."},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )

        if not record_payment_event(event_id, event_type):
            return Response({"status": "already_processed"}, status=status.HTTP_200_OK)

        if event_type == EVENEMENT_PAIEMENT_ECHOUE:
            logger.warning("Paiement échoué : %s", objet.get("payment_id"))
            log_action(
                request=request,
                action=ActionType.PAIEMENT_ECHEC,
                # Rattaché au client de la commande pour l'anti-fraude.
                actor=client_de_la_commande(objet),
                target_type="paiement",
                target_id=str(objet.get("payment_id", ""))[:64],
                result=Result.ECHEC,
                detail="paiement refusé par Hyperswitch",
            )

        return Response({"status": "ok"}, status=status.HTTP_200_OK)

    def _paiement_reussi(self, event_id: str, event_type: str, objet: dict):
        payment_id = objet.get("payment_id")
        if not isinstance(payment_id, str) or not payment_id:
            return Response(
                {"detail": "Payload invalide."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            resultat = paiement_confirme_par_api(payment_id)
        except hyperswitch_client.HyperswitchError:
            # Pas d'enregistrement de l'événement : le renvoi sera traité.
            return Response(
                {"detail": "Vérification du paiement impossible."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if not record_payment_event(event_id, event_type):
            return Response({"status": "already_processed"}, status=status.HTTP_200_OK)

        if resultat is None:
            log_action(
                request=None,
                action=ActionType.PAIEMENT_ECHEC,
                target_type="paiement",
                target_id=payment_id[:64],
                result=Result.ECHEC,
                detail="Webhook signé non confirmé par l'API Hyperswitch",
            )
            return Response({"status": "ignored"}, status=status.HTTP_200_OK)

        commande, _paiement = resultat
        mark_commande_paid(commande, payment_id)
        return Response({"status": "ok"}, status=status.HTTP_200_OK)


class RecuPagination(PageNumberPagination):
    page_size = 20


class RecuListView(ListAPIView):
    permission_classes: ClassVar[list] = [IsAuthenticated]
    serializer_class = RecuSerializer
    pagination_class = RecuPagination

    def get_queryset(self):
        return Recu.objects.filter(user=self.request.user)


class RecuDetailView(Introuvable404Mixin, RetrieveAPIView):
    permission_classes: ClassVar[list] = [IsAuthenticated]
    serializer_class = RecuSerializer
    lookup_field = "id"

    def get_queryset(self):
        return Recu.objects.filter(user=self.request.user)
