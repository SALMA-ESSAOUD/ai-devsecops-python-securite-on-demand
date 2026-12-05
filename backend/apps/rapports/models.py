"""
Modèles Rapport et JetonTelechargement (EF-10, EF-11, ENF-S08).

Rapport :
- rattaché à une seule commande (OneToOne, PROTECT) ;
- seul le fichier chiffré est stocké, sous un nom aléatoire généré par le
  serveur (aucun nom fourni par l'utilisateur : pas de traversée de
  répertoire) ; la DEK enveloppée et la version de clé sont en base ;
- l'empreinte SHA-256 du contenu clair est vérifiée à chaque lecture ;
- immuable et non supprimable : c'est un livrable et une preuve.

JetonTelechargement (lien signé à durée limitée) :
- jeton aléatoire de 256 bits ; seule son empreinte SHA-256 est stockée
  (une fuite de la base ne donne aucun lien utilisable) ;
- lié à un utilisateur, valable RAPPORT_LIEN_DUREE_SECONDES, à usage unique ;
- consommé par un UPDATE conditionnel : deux requêtes simultanées avec le
  même jeton ne peuvent pas toutes deux aboutir.
"""

import hashlib
import secrets
import uuid
from datetime import timedelta
from typing import ClassVar

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models
from django.utils import timezone

from apps.missions.models import Commande


class RapportQuerySet(models.QuerySet):
    def du_client(self, user):
        if user is None or not getattr(user, "is_authenticated", False):
            return self.none()
        return self.filter(commande__client=user)

    def delete(self):
        raise PermissionDenied("Les rapports ne peuvent pas être supprimés.")


class Rapport(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    commande = models.OneToOneField(
        Commande, on_delete=models.PROTECT, related_name="rapport", editable=False
    )
    nom_stockage = models.CharField(max_length=64, unique=True, editable=False)
    cle_enveloppee = models.BinaryField(editable=False)
    cle_version = models.CharField(max_length=16, editable=False)
    empreinte_sha256 = models.CharField(max_length=64, editable=False)
    taille_octets = models.PositiveIntegerField(editable=False)
    depose_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="rapports_deposes",
        editable=False,
    )
    depose_le = models.DateTimeField(auto_now_add=True)

    objects = RapportQuerySet.as_manager()

    class Meta:
        ordering: ClassVar[list[str]] = ["-depose_le"]
        verbose_name = "rapport"
        verbose_name_plural = "rapports"
        constraints: ClassVar[list] = [
            models.CheckConstraint(
                condition=models.Q(empreinte_sha256__regex=r"^[0-9a-f]{64}$"),
                name="rapport_empreinte_hex",
            ),
            models.CheckConstraint(
                condition=models.Q(taille_octets__gt=0),
                name="rapport_taille_positive",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError(
                "Un rapport déposé n'est pas modifiable.", code="rapport_immuable"
            )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("Un rapport ne peut pas être supprimé.")

    @property
    def nom_telechargement(self) -> str:
        # Nom construit par le serveur : aucun risque d'injection d'en-tête.
        return f"rapport-{self.commande_id}.pdf"

    def __str__(self):
        return f"Rapport de la commande {self.commande_id}"


def _hacher(jeton: str) -> str:
    return hashlib.sha256(jeton.encode()).hexdigest()


class JetonInvalide(Exception):
    """Jeton inconnu, expiré, déjà utilisé ou appartenant à un autre compte.
    Un seul type d'erreur : on ne révèle pas lequel de ces cas s'applique."""


class JetonTelechargementManager(models.Manager):
    def emettre(self, *, rapport, utilisateur):
        """Crée un jeton et renvoie (jeton_en_clair, objet). Le clair n'est
        jamais stocké : il n'existe que dans la réponse au client."""
        jeton = secrets.token_urlsafe(32)
        duree = settings.RAPPORT_LIEN_DUREE_SECONDES
        objet = self.create(
            rapport=rapport,
            utilisateur=utilisateur,
            jeton_hash=_hacher(jeton),
            expire_le=timezone.now() + timedelta(seconds=duree),
        )
        return jeton, objet

    def consommer(self, *, jeton, utilisateur):
        """Valide et invalide le jeton en une seule requête atomique."""
        if not isinstance(jeton, str) or not 20 <= len(jeton) <= 128:
            raise JetonInvalide()
        maintenant = timezone.now()
        filtre = self.filter(
            jeton_hash=_hacher(jeton),
            utilisateur=utilisateur,
            utilise_le__isnull=True,
            expire_le__gt=maintenant,
        )
        objet = filtre.select_related("rapport__commande").first()
        if objet is None or filtre.update(utilise_le=maintenant) != 1:
            raise JetonInvalide()
        return objet.rapport


class JetonTelechargement(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    rapport = models.ForeignKey(
        Rapport, on_delete=models.CASCADE, related_name="jetons"
    )
    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+"
    )
    jeton_hash = models.CharField(max_length=64, unique=True)
    cree_le = models.DateTimeField(auto_now_add=True)
    expire_le = models.DateTimeField(db_index=True)
    utilise_le = models.DateTimeField(null=True, blank=True)

    objects = JetonTelechargementManager()

    class Meta:
        verbose_name = "jeton de téléchargement"
        verbose_name_plural = "jetons de téléchargement"
