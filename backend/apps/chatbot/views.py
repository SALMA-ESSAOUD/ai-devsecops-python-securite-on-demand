from typing import ClassVar

from django.db import transaction
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .exceptions import ChatServiceError
from .groq_client import get_chat_response
from .models import ConversationMessage
from .security import detect_prompt_injection
from .serializers import ChatMessageSerializer
from .throttles import ChatRateThrottle


class ChatView(APIView):
    permission_classes: ClassVar = [IsAuthenticated]
    throttle_classes: ClassVar = [ChatRateThrottle]

    def post(self, request: Request) -> Response:
        serializer = ChatMessageSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=400)

        session_id: str = serializer.validated_data["session_id"]
        message: str = serializer.validated_data["message"]

        if detect_prompt_injection(message):
            return Response(
                {"error": "Message refusé : contenu non autorisé."},
                status=400,
            )

        # Retrieve last 10 messages for context (scoped to the owner)
        history = list(
            ConversationMessage.objects.filter(
                session_id=session_id, user=request.user
            )
            .order_by("-created_at")[:10]
        )
        history.reverse()

        # Build message list for Groq
        groq_messages = [
            {"role": msg.role, "content": msg.content} for msg in history
        ]
        groq_messages.append({"role": "user", "content": message})

        try:
            reply = get_chat_response(groq_messages)
        except ChatServiceError as exc:
            return Response({"error": str(exc)}, status=503)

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

        messages = (
            ConversationMessage.objects.filter(
                session_id=session_id, user=request.user
            )
            .order_by("-created_at")[:20]
        )
        messages_list = [
            {
                "role": m.role,
                "content": m.content,
                "created_at": m.created_at.isoformat(),
            }
            for m in reversed(list(messages))
        ]
        return Response({"session_id": session_id, "messages": messages_list})
