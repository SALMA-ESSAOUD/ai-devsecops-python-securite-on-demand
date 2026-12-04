import re

from rest_framework import serializers


class ChatMessageSerializer(serializers.Serializer):
    session_id = serializers.CharField(max_length=64)
    message = serializers.CharField(max_length=2000)

    def validate_session_id(self, value: str) -> str:
        if not re.fullmatch(r"[a-zA-Z0-9\-]{8,64}", value):
            raise serializers.ValidationError(
                "session_id must be 8-64 alphanumeric characters or hyphens."
            )
        return value

    def validate_message(self, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise serializers.ValidationError("Message must not be empty.")
        return stripped
