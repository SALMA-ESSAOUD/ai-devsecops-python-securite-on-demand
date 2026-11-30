"""Serializer en lecture seule pour l'endpoint admin du journal d'audit."""
from typing import ClassVar

from rest_framework import serializers

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    actor_email = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields: ClassVar[list[str]] = [
            "id",
            "actor_email",
            "action",
            "target_type",
            "target_id",
            "ip_address",
            "result",
            "detail",
            "created_at",
        ]
        read_only_fields: ClassVar[list[str]] = fields

    def get_actor_email(self, obj):
        return obj.actor.email if obj.actor else "anonyme"
