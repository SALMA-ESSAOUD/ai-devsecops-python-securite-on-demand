"""
Modèle AuditLog — journal d'audit horodaté (EF-19, ENF-S13).

Chaque entrée enregistre :
  - l'acteur (utilisateur authentifié ou None pour les anonymes) ;
  - l'action réalisée (voir ActionType) ;
  - l'objet cible (type + identifiant sous forme de texte) ;
  - l'adresse IP du client ;
  - le résultat (succès ou échec) ;
  - l'horodatage UTC automatique.

Données sensibles exclues : mots de passe, jetons, données de carte (ENF-S13).
La table est en append-only : pas de mise à jour ni de suppression via l'ORM.
"""
import uuid
from typing import ClassVar

from django.conf import settings
from django.db import models


class ActionType(models.TextChoices):
    # Comptes
    INSCRIPTION = "inscription", "Inscription"
    CONNEXION = "connexion", "Connexion"
    ECHEC_CONNEXION = "echec_connexion", "Échec de connexion"
    DECONNEXION = "deconnexion", "Déconnexion"
    REINIT_MDP = "reinit_mdp", "Réinitialisation du mot de passe"
    # Commandes et missions
    COMMANDE_CREEE = "commande_creee", "Commande créée"
    ETAT_MISSION = "etat_mission", "Changement d'état de mission"
    # Paiements
    PAIEMENT_INITIE = "paiement_initie", "Paiement initié"
    PAIEMENT_CONFIRME = "paiement_confirme", "Paiement confirmé"
    PAIEMENT_ECHEC = "paiement_echec", "Échec de paiement"
    REMBOURSEMENT = "remboursement", "Remboursement"
    # Rapports
    RAPPORT_DEPOSE = "rapport_depose", "Rapport déposé"
    RAPPORT_TELECHARGE = "rapport_telecharge", "Rapport téléchargé"
    # Administration
    CATALOGUE_MODIFIE = "catalogue_modifie", "Catalogue modifié"


class Result(models.TextChoices):
    SUCCES = "succes", "Succès"
    ECHEC = "echec", "Échec"


class AuditLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Nullable : un anonyme (tentative de connexion avec email inconnu) n'a pas
    # d'objet User. On utilise SET_NULL pour ne pas perdre les logs si un compte
    # est supprimé.
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
        db_index=True,
    )
    action = models.CharField(
        max_length=32, choices=ActionType.choices, db_index=True
    )
    # Stocke "commande:uuid", "rapport:uuid", "utilisateur:uuid", etc.
    target_type = models.CharField(max_length=64, blank=True, default="")
    target_id = models.CharField(max_length=128, blank=True, default="")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    result = models.CharField(
        max_length=8, choices=Result.choices, default=Result.SUCCES
    )
    # Champ libre pour des détails non-sensibles (ex: "état précédent → nouveau")
    detail = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering: ClassVar[list[str]] = ["-created_at"]
        # Lecture seule via l'ORM : on désactive update et delete au niveau DB
        # via des permissions, mais on documente l'intention ici.
        verbose_name = "journal d'audit"
        verbose_name_plural = "journaux d'audit"

    def __str__(self):
        actor_str = str(self.actor) if self.actor else "anonyme"
        return (
            f"{self.created_at:%Y-%m-%d %H:%M:%S} | "
            f"{actor_str} | {self.action} | {self.result}"
        )
