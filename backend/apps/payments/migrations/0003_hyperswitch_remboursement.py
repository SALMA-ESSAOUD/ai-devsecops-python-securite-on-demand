"""Passage de Stripe à Hyperswitch (TP2) et ajout des remboursements.

Renommages sans perte de données : la table d'anti-rejeu et la référence du
reçu gardent leur contenu.
"""
import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("missions", "0001_initial"),
        ("payments", "0002_recu"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RenameModel(
            old_name="ProcessedStripeEvent",
            new_name="ProcessedPaymentEvent",
        ),
        migrations.RenameField(
            model_name="recu",
            old_name="reference_stripe",
            new_name="reference_paiement",
        ),
        migrations.AlterField(
            model_name="recu",
            name="devise",
            field=models.CharField(default="mad", max_length=3),
        ),
        migrations.CreateModel(
            name="Remboursement",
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
                ("montant_centimes", models.PositiveIntegerField()),
                ("devise", models.CharField(max_length=3)),
                ("motif", models.CharField(max_length=255)),
                (
                    "statut",
                    models.CharField(
                        choices=[
                            ("en_cours", "En cours"),
                            ("reussi", "Réussi"),
                            ("echec", "Échec"),
                        ],
                        default="en_cours",
                        max_length=16,
                    ),
                ),
                (
                    "reference_remboursement",
                    models.CharField(blank=True, max_length=255),
                ),
                ("cree_le", models.DateTimeField(auto_now_add=True)),
                ("maj_le", models.DateTimeField(auto_now=True)),
                (
                    "commande",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="remboursement",
                        to="missions.commande",
                    ),
                ),
                (
                    "demande_par",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="remboursements_demandes",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["-cree_le"],
            },
        ),
    ]
