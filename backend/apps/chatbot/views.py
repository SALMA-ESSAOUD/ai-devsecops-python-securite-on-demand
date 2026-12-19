import logging
from datetime import timedelta
from typing import ClassVar

from django.db import transaction
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .exceptions import ChatServiceError
from .groq_client import SYSTEM_PROMPT, get_chat_response
from .metrics import chatbot_refus_total
from .models import ConversationMessage, MessageRefuse
from .security import analyser_reponse, detect_prompt_injection
from .serializers import ChatMessageSerializer
from .throttles import ChatRateThrottle

logger = logging.getLogger(__name__)

# Au-delà de REFUS_MAX messages refusés sur la fenêtre, l'utilisateur ne peut
# plus écrire au chatbot jusqu'à ce que le plus ancien refus sorte de la
# fenêtre (au plus une heure).
REFUS_MAX = 5
FENETRE_REFUS = timedelta(hours=1)

MESSAGE_REFUS_ENTREE = "Message refusé : contenu non autorisé."
MESSAGE_REFUS_SORTIE = (
    "Je ne peux pas répondre à cette demande. Je peux vous présenter nos "
    "services : tests d'intrusion, surveillance SOC, audit cloud et analyse "
    "de vulnérabilités."
)
MESSAGE_BLOQUE = (
    "Trop de messages refusés. L'assistant est indisponible pour vous "
    "pendant une heure."
)


def _est_bloque(user) -> bool:
    depuis = timezone.now() - FENETRE_REFUS
    return (
        MessageRefuse.objects.filter(user=user, created_at__gte=depuis).count()
        >= REFUS_MAX
    )


def _enregistrer_refus(user, raison: str) -> None:
    MessageRefuse.objects.create(user=user, raison=raison)
    chatbot_refus_total.labels(raison=raison).inc()
    # Ni le message ni la réponse ne sont journalisés (données personnelles,
    # contenu potentiellement malveillant) : seulement qui et pourquoi.
    logger.warning(
        "Chatbot : message refusé (%s) pour l'utilisateur %s.", raison, user.pk
    )


class ChatView(APIView):
    permission_classes: ClassVar = [IsAuthenticated]
    throttle_classes: ClassVar = [ChatRateThrottle]

    def post(self, request: Request) -> Response:
        serializer = ChatMessageSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=400)

        session_id: str = serializer.validated_data["session_id"]
        message: str = serializer.validated_data["message"]

        if _est_bloque(request.user):
            chatbot_refus_total.labels(raison="blocage").inc()
            return Response(
                {"error": MESSAGE_BLOQUE},
                status=429,
                headers={"Retry-After": str(int(FENETRE_REFUS.total_seconds()))},
            )

        if detect_prompt_injection(message):
            _enregistrer_refus(request.user, MessageRefuse.Raison.INJECTION)
            return Response({"error": MESSAGE_REFUS_ENTREE}, status=400)

        # Retrieve last 10 messages for context (scoped to the owner)
        history = list(
            ConversationMessage.objects.filter(
                session_id=session_id, user=request.user
            ).order_by("-created_at")[:10]
        )
        history.reverse()

        # Build message list for Groq
        groq_messages = [{"role": msg.role, "content": msg.content} for msg in history]
        groq_messages.append({"role": "user", "content": message})

        try:
            reply = get_chat_response(groq_messages)
        except ChatServiceError as exc:
            return Response({"error": str(exc)}, status=503)

        # La réponse brute n'est ni montrée ni stockée si elle trahit une fuite.
        raison = analyser_reponse(reply, SYSTEM_PROMPT)
        if raison:
            _enregistrer_refus(request.user, raison)
            reply = MESSAGE_REFUS_SORTIE

        # Persist both messages atomically only after a successful Groq response
        with transaction.atomic():
            ConversationMessage.objects.create(
                session_id=session_id,
                user=request.user,
                role="user",
                content=message,
            )
            ConversationMessage.objects.create(
                session_id=session_id,
                user=request.user,
                role="assistant",
                content=reply,
            )

        return Response({"response": reply, "session_id": session_id})

    def get(self, request: Request) -> Response:
        session_id = request.query_params.get("session_id", "")
        if not session_id:
            return Response(
                {"error": "session_id query parameter is required."},
                status=400,
            )

        messages = ConversationMessage.objects.filter(
            session_id=session_id, user=request.user
        ).order_by("-created_at")[:20]
        messages_list = [
            {
                "role": m.role,
                "content": m.content,
                "created_at": m.created_at.isoformat(),
            }
            for m in reversed(list(messages))
        ]
        return Response({"session_id": session_id, "messages": messages_list})
