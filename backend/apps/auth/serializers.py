"""
Serializers de l'authentification (tâche 2.1).

- RegisterSerializer : valide l'inscription (EF-01).
- LoginSerializer   : hérite de TokenObtainPairSerializer pour JWT (EF-02).
  Remplace le serializer par défaut de SimpleJWT via
  SIMPLE_JWT[TOKEN_OBTAIN_SERIALIZER].

Règles de mot de passe (politique de complexité, ENF-S01) :
  - 8 caractères minimum
  - au moins une lettre majuscule
  - au moins une lettre minuscule
  - au moins un chiffre
"""
import re
from typing import ClassVar

from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

User = get_user_model()

PASSWORD_PATTERN = re.compile(
    r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{8,}$"
)


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields: ClassVar[list[str]] = ["email", "password"]

    def validate_password(self, value):
        if not PASSWORD_PATTERN.match(value):
            raise serializers.ValidationError(
                "Le mot de passe doit contenir au moins 8 caractères, "
                "une majuscule, une minuscule et un chiffre."
            )
        return value

    def create(self, validated_data):
        return User.objects.create_user(
            email=validated_data["email"],
            password=validated_data["password"],
        )


class LoginSerializer(TokenObtainPairSerializer):
    """
    Surcharge minimale : le message d'erreur en cas d'identifiants incorrects
    ne révèle pas si c'est l'email ou le mot de passe qui est faux (menace T04).
    """

    def validate(self, attrs):
        try:
            return super().validate(attrs)
        except Exception:
            raise serializers.ValidationError(
                {"detail": "Identifiants incorrects."}
            )


class UserMeSerializer(serializers.ModelSerializer):
    """Représentation publique du profil connecté — aucun champ sensible."""

    class Meta:
        model = User
        fields: ClassVar[list[str]] = ["id", "email", "role", "created_at"]
        read_only_fields: ClassVar[list[str]] = [
            "id", "email", "role", "created_at"
        ]


class PasswordResetRequestSerializer(serializers.Serializer):
    """Serializer pour la demande de réinitialisation (email uniquement)."""

    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    """Serializer pour la confirmation (uid + token + nouveau mot de passe)."""

    uid = serializers.CharField()
    token = serializers.CharField()
    password = serializers.CharField(write_only=True, min_length=8)

    def validate_password(self, value):
        if not PASSWORD_PATTERN.match(value):
            raise serializers.ValidationError(
                "Le mot de passe doit contenir au moins 8 caractères, "
                "une majuscule, une minuscule et un chiffre."
            )
        return value
