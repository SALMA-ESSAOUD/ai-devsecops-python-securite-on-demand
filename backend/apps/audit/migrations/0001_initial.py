import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AuditLog",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "action",
                    models.CharField(
                        choices=[
                            ("inscription", "Inscription"),
                            ("connexion", "Connexion"),
                            ("echec_connexion", "Échec de connexion"),
                            ("deconnexion", "Déconnexion"),
                            ("reinit_mdp", "Réinitialisation du mot de passe"),
                            ("commande_creee", "Commande créée"),
                            ("etat_mission", "Changement d'état de mission"),
                            ("paiement_initie", "Paiement initié"),
                            ("paiement_confirme", "Paiement confirmé"),
                            ("paiement_echec", "Échec de paiement"),
                            ("remboursement", "Remboursement"),
                            ("rapport_depose", "Rapport déposé"),
                            ("rapport_telecharge", "Rapport téléchargé"),
                            ("catalogue_modifie", "Catalogue modifié"),
                        ],
                        db_index=True,
                        max_length=32,
                    ),
                ),
                (
                    "target_type",
                    models.CharField(blank=True, default="", max_length=64),
                ),
                (
                    "target_id",
                    models.CharField(blank=True, default="", max_length=128),
                ),
                (
                    "ip_address",
                    models.GenericIPAddressField(blank=True, null=True),
                ),
                (
                    "result",
                    models.CharField(
                        choices=[("succes", "Succès"), ("echec", "Échec")],
                        default="succes",
                        max_length=8,
                    ),
                ),
                (
                    "detail",
                    models.CharField(blank=True, default="", max_length=255),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, db_index=True),
                ),
                (
                    "actor",
                    models.ForeignKey(
                        blank=True,
                        db_index=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="audit_logs",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "journal d'audit",
                "verbose_name_plural": "journaux d'audit",
                "ordering": ["-created_at"],
            },
        ),
    ]
