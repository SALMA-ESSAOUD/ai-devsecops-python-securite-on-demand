"""
Purge du journal d'audit au-delà de la durée de conservation (RGPD,
minimisation : 90 jours par défaut).

    python manage.py purger_journal_audit            # 90 jours
    python manage.py purger_journal_audit --jours 180
    python manage.py purger_journal_audit --simulation

À planifier une fois par jour (cron, CronJob Kubernetes...).
"""
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.audit.models import AuditLog

CONSERVATION_JOURS = 90
MINIMUM_JOURS = 30  # garde-fou : on ne détruit pas des traces trop récentes


class Command(BaseCommand):
    help = "Supprime les entrées du journal d'audit plus anciennes que N jours."

    def add_arguments(self, parser):
        parser.add_argument("--jours", type=int, default=CONSERVATION_JOURS)
        parser.add_argument(
            "--simulation",
            action="store_true",
            help="Compte les entrées concernées sans rien supprimer.",
        )

    def handle(self, *args, jours, simulation, **options):
        if jours < MINIMUM_JOURS:
            raise CommandError(
                f"Durée de conservation trop courte ({jours} j) : "
                f"minimum {MINIMUM_JOURS} jours."
            )
        limite = timezone.now() - timedelta(days=jours)
        anciennes = AuditLog.objects.filter(created_at__lt=limite)
        if simulation:
            self.stdout.write(
                f"{anciennes.count()} entrée(s) antérieure(s) au "
                f"{limite:%Y-%m-%d} seraient supprimées."
            )
            return
        supprimees, _ = anciennes.delete()
        self.stdout.write(
            self.style.SUCCESS(
                f"{supprimees} entrée(s) antérieure(s) au {limite:%Y-%m-%d} "
                "supprimée(s)."
            )
        )
