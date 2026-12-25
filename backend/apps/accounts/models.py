"""
Modèle Utilisateur de la plateforme (tâche 1.1).

Contrat d'interface (voir le document « Organisation du travail ») :
- AUTH_USER_MODEL = "accounts.User", défini dès la première migration ;
- clé primaire UUID (identifiants non énumérables, menace T07) ;
- email unique, stocké en minuscules (menace T04 : pas de doublons par la casse) ;
- rôle : client ou admin (EF-04) ;
- aucun secret ni donnée sensible renvoyé par défaut ; le secret TOTP est
  chiffré en base (AppareilTOTP).
"""
import logging
import uuid
from typing import ClassVar

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django_otp.plugins.otp_totp.models import TOTPDevice

from . import chiffrement_totp

logger = logging.getLogger(__name__)


class Role(models.TextChoices):
    CLIENT = "client", "Client"
    ADMIN = "admin", "Administrateur"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email or not str(email).strip():
            raise ValueError("L'adresse électronique est obligatoire.")
        user = self.model(email=str(email).strip().lower(), **extra_fields)
        # password=None => mot de passe inutilisable (jamais de valeur en clair).
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", Role.CLIENT)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields["role"] = Role.ADMIN
        return self._create_user(email, password, **extra_fields)


class User(AbstractBaseUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(max_length=254, unique=True)
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.CLIENT)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = []

    def save(self, *args, **kwargs):
        # Normalisation unique : l'email est toujours comparé en minuscules.
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    @property
    def is_admin(self):
        return self.role == Role.ADMIN

    def __str__(self):
        return self.email


class SessionRevoquee(models.Model):
    """Session fermée par l'utilisateur : ses JWT sont refusés avant leur
    expiration (voir apps.auth.authentification). Ligne inutile, et donc
    supprimée, une fois ``expire_le`` passé."""

    sid = models.UUIDField(primary_key=True, editable=False)
    expire_le = models.DateTimeField(db_index=True)

    def __str__(self):
        return str(self.sid)


class AppareilTOTP(TOTPDevice):
    """Appareil TOTP de django-otp dont le secret est chiffré en base.

    Même table que ``TOTPDevice`` (modèle proxy). Le secret n'est déchiffré
    qu'en mémoire, au moment de vérifier un code ou d'afficher le QR code. Une
    valeur encore en clair reste lisible et est chiffrée à l'écriture suivante."""

    class Meta:
        proxy = True

    @property
    def bin_key(self):
        if chiffrement_totp.est_chiffre(self.key):
            return chiffrement_totp.dechiffrer(self.key, self.user_id)
        return super().bin_key

    def save(self, *args, **kwargs):
        if not chiffrement_totp.est_chiffre(self.key):
            self.key = chiffrement_totp.chiffrer(super().bin_key, self.user_id)
        super().save(*args, **kwargs)

    def verify_token(self, token):
        try:
            return super().verify_token(token)
        except chiffrement_totp.SecretIllisible:
            # Refus et non erreur 500 : la clé a changé sans conserver
            # l'ancienne (docs/securite/ROTATION_SECRETS.md).
            logger.error("Secret TOTP illisible : clé de chiffrement changée ?")
            return False
