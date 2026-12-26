"""
Serializers de l'authentification (tâche 2.1).

- RegisterSerializer : valide l'inscription (EF-01).
- LoginSerializer   : hérite de TokenObtainPairSerializer pour JWT (EF-02).
  Remplace le serializer par défaut de SimpleJWT via
  SIMPLE_JWT[TOKEN_OBTAIN_SERIALIZER].

Règles de mot de passe : AUTH_PASSWORD_VALIDATORS (12 à 128 caractères, sans
règle de composition, mots de passe courants refusés).
"""
from typing import ClassVar

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as ErreurDjango
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .authentification import ouvrir_session

User = get_user_model()


def valider_nouveau_mot_de_passe(mot_de_passe, user, champ="password"):
    """Applique AUTH_PASSWORD_VALIDATORS ; erreurs DRF sous la clé ``champ``."""
    try:
        validate_password(mot_de_passe, user)
    except ErreurDjango as exc:
        raise serializers.ValidationError({champ: exc.messages}) from exc


def champ_mot_de_passe():
    # trim_whitespace=False : le mot de passe est pris exactement comme saisi.
    return serializers.CharField(write_only=True, trim_whitespace=False)


class RegisterSerializer(serializers.ModelSerializer):
    password = champ_mot_de_passe()

    class Meta:
        model = User
        fields: ClassVar[list[str]] = ["email", "password"]

    def validate(self, attrs):
        valider_nouveau_mot_de_passe(attrs["password"], User(email=attrs["email"]))
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(
            email=validated_data["email"],
            password=validated_data["password"],
        )


class LoginSerializer(TokenObtainPairSerializer):
    """
    Surcharge minimale : le message d'erreur en cas d'identifiants incorrects
    ne révèle pas si c'est l'email ou le mot de passe qui est faux (EF-05).
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password"].trim_whitespace = False

    @classmethod
    def get_token(cls, user):
        return ouvrir_session(super().get_token(user))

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
    password = champ_mot_de_passe()


class ChangementMotDePasseSerializer(serializers.Serializer):
    """Mot de passe actuel + nouveau (utilisateur connecté)."""

    password = champ_mot_de_passe()
    new_password = champ_mot_de_passe()


class ChangementEmailSerializer(serializers.Serializer):
    """Mot de passe actuel + nouvelle adresse (utilisateur connecté)."""

    password = champ_mot_de_passe()
    email = serializers.EmailField(max_length=254)

    def validate_email(self, email):
        # Même normalisation que User.save().
        return email.strip().lower()


class ConfirmationEmailSerializer(serializers.Serializer):
    jeton = serializers.CharField(max_length=1000)
