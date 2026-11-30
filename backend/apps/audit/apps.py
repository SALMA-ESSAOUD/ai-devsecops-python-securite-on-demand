from django.apps import AppConfig


class AuditConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.audit"

    def ready(self):
        # Branche les signaux dès que l'app est chargée.
        import apps.audit.signals  # noqa: F401
