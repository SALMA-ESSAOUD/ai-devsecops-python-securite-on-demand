"""
Rotation de la clé maître des rapports (ENF-S08, ENF-S09).

Ré-enveloppe, avec la clé active (RAPPORTS_CLE_ACTIVE), la clé de données de
chaque rapport chiffré avec une version plus ancienne. Les fichiers ne sont
pas réécrits. Procédure complète : docs/securite/ROTATION_SECRETS.md.

    python manage.py rotation_cles_rapports --simulation   # aperçu, aucun changement
    python manage.py rotation_cles_rapports                 # rotation
"""

from django.core.exceptions import ImproperlyConfigured
from django.core.management.base import BaseCommand, CommandError

from apps.rapports.services import reenvelopper_rapports


class Command(BaseCommand):
    help = "Ré-enveloppe les clés des rapports avec la clé maître active."

    def add_arguments(self, parser):
        parser.add_argument(
            "--simulation",
            action="store_true",
            help="Vérifie et compte les rapports concernés sans rien modifier.",
        )
        parser.add_argument(
            "--sans-verification",
            action="store_true",
            help=(
                "Ne relit pas les fichiers avant et après (plus rapide, "
                "déconseillé : un rapport altéré ne serait pas signalé)."
            ),
        )

    def handle(self, *args, **options):
        try:
            bilan = reenvelopper_rapports(
                simulation=options["simulation"],
                verifier=not options["sans_verification"],
            )
        except ImproperlyConfigured as exc:
            raise CommandError(f"Configuration des clés invalide : {exc}") from exc

        mode = " (simulation : aucune modification)" if options["simulation"] else ""
        self.stdout.write(
            f"Rapports à traiter : {bilan.a_traiter} ; "
            f"ré-enveloppés : {bilan.reenveloppes} ; échecs : {len(bilan.echecs)}{mode}"
        )
        if bilan.echecs:
            for pk in bilan.echecs:
                self.stderr.write(f"  échec : rapport {pk}")
            raise CommandError(
                "Rotation incomplète : ne retirez pas l'ancienne clé avant d'avoir "
                "traité ces rapports."
            )
        if not options["simulation"]:
            self.stdout.write(
                self.style.SUCCESS(
                    "Tous les rapports utilisent la clé active. L'ancienne version "
                    "peut être retirée de RAPPORTS_CLES."
                )
            )
