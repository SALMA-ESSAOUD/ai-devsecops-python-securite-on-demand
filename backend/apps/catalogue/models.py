"""
Modèle Offre — catalogue des prestations de sécurité (EF-07, EF-12).

Contrat d'interface partagé (P3, livré en début de projet) :
- clé primaire UUID (identifiants non énumérables, menace T11) ;
- le prix est stocké en centimes entiers (jamais de float) et n'est fixé
  que côté serveur : aucune API client ne peut l'écrire (EF-14, T17) ;
- une offre n'est jamais supprimée physiquement : on la désactive
  (``active=False``) pour préserver l'historique des commandes (PROTECT) ;
- les contraintes de cohérence sont aussi posées en base (CheckConstraint),
  pour qu'un contournement de l'ORM ne puisse pas créer d'offre invalide.
"""
import uuid
from typing import ClassVar

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

# Bornes métier : une prestation fictive coûte entre 1 et 100 000 unités de
# la devise (MAD par défaut) et dure entre 1 et 365 jours. Elles bloquent les
# valeurs absurdes ou négatives (dépassement, montant nul) avant même l'appel
# au service de paiement.
PRIX_MIN_CENTIMES = 100
PRIX_MAX_CENTIMES = 10_000_000
DUREE_MIN_JOURS = 1
DUREE_MAX_JOURS = 365


class OffreQuerySet(models.QuerySet):
    def actives(self):
        """Offres visibles dans le catalogue public."""
        return self.filter(active=True)


class Offre(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Identifiant lisible et stable (URL, données de démonstration).
    slug = models.SlugField(max_length=64, unique=True)
    intitule = models.CharField(max_length=120)
    description = models.TextField(max_length=2000)
    prix_centimes = models.PositiveIntegerField(
        validators=[
            MinValueValidator(PRIX_MIN_CENTIMES),
            MaxValueValidator(PRIX_MAX_CENTIMES),
        ],
        help_text="Prix TTC en centimes, fixé uniquement côté serveur.",
    )
    devise = models.CharField(max_length=3, default="mad")
    duree_jours = models.PositiveSmallIntegerField(
        validators=[
            MinValueValidator(DUREE_MIN_JOURS),
            MaxValueValidator(DUREE_MAX_JOURS),
        ],
    )
    active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = OffreQuerySet.as_manager()

    class Meta:
        ordering: ClassVar[list[str]] = ["prix_centimes", "intitule"]
        verbose_name = "offre"
        verbose_name_plural = "offres"
        constraints: ClassVar[list] = [
            models.CheckConstraint(
                condition=models.Q(
                    prix_centimes__gte=PRIX_MIN_CENTIMES,
                    prix_centimes__lte=PRIX_MAX_CENTIMES,
                ),
                name="offre_prix_borne",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    duree_jours__gte=DUREE_MIN_JOURS,
                    duree_jours__lte=DUREE_MAX_JOURS,
                ),
                name="offre_duree_bornee",
            ),
            models.CheckConstraint(
                condition=models.Q(devise__in=["eur", "mad", "usd"]),
                name="offre_devise_autorisee",
            ),
        ]

    def save(self, *args, **kwargs):
        # Normalisation : code ISO 4217 stocké en minuscules (envoyé en
        # majuscules à Hyperswitch par le module de paiement).
        self.devise = (self.devise or "").strip().lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.intitule} ({self.prix_centimes / 100:.2f} {self.devise})"
