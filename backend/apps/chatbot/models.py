import uuid
from typing import ClassVar

from django.conf import settings
from django.db import models


class ConversationMessage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversation_messages",
    )
    session_id = models.CharField(max_length=64, db_index=True)
    role = models.CharField(max_length=16)  # "user" or "assistant"
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering: ClassVar[list[str]] = ["created_at"]

    def __str__(self) -> str:
        return f"{self.role}:{self.session_id[:8]}"


class MessageRefuse(models.Model):
    """
    Trace d'un message refusé par le chatbot (entrée ou sortie).

    Sert au blocage temporaire d'un utilisateur qui insiste et à l'enquête en
    cas d'incident. Le contenu du message n'est pas conservé : seulement qui,
    quand et pourquoi.
    """

    class Raison(models.TextChoices):
        INJECTION = "injection", "Injection de prompt en entrée"
        CANARI = "canari", "Canari du prompt système dans la réponse"
        PROMPT_SYSTEME = "prompt_systeme", "Phrase du prompt système dans la réponse"
        IMAGE_MARKDOWN = "image_markdown", "Image Markdown dans la réponse"
        LIEN_EXTERNE = "lien_externe", "Lien externe dans la réponse"
        SECRET = "secret", "Secret dans la réponse"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chatbot_refus",
    )
    raison = models.CharField(max_length=32, choices=Raison.choices)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering: ClassVar[list[str]] = ["-created_at"]
        verbose_name = "message refusé du chatbot"

    def __str__(self) -> str:
        return f"{self.raison}:{self.user_id}"
