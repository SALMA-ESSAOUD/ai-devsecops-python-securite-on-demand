"""
Envoi de l'email de réinitialisation du mot de passe.

En développement (EMAIL_BACKEND = console), le lien est affiché dans les logs
du serveur. En production, un vrai backend SMTP est configuré via les variables
d'environnement.

Le message ne révèle jamais si l'email existe (EF-05 — menace T04) : la vue
appelle send_reset_email() uniquement si l'utilisateur existe, mais renvoie
toujours la même réponse au client.
"""
import logging

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)

FRONTEND_URL = getattr(settings, "FRONTEND_URL", "http://localhost:8080")


def send_reset_email(user, token: str) -> None:
    """Envoie (ou logue) le lien de réinitialisation."""
    # Jeton dans le fragment (#) : le navigateur ne l'envoie pas au serveur, il
    # n'apparaît donc ni dans les journaux nginx ni dans l'en-tête Referer.
    reset_url = f"{FRONTEND_URL}/reinitialisation/confirmer#token={token}&uid={user.pk}"
    subject = "Réinitialisation de votre mot de passe — SecOnDemand"
    message = (
        f"Bonjour,\n\n"
        f"Cliquez sur le lien ci-dessous pour réinitialiser votre mot de passe.\n"
        f"Ce lien est valable 15 minutes.\n\n"
        f"{reset_url}\n\n"
        f"Si vous n'avez pas demandé cette réinitialisation, ignorez cet email.\n\n"
        f"L'équipe SecOnDemand"
    )
    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=getattr(
                settings, "DEFAULT_FROM_EMAIL", "noreply@secondemand.local"
            ),
            recipient_list=[user.email],
            fail_silently=False,
        )
    except Exception:
        # En dev (console backend), l'email s'affiche dans les logs.
        # En prod, une vraie erreur SMTP est loguée mais ne bloque pas la réponse.
        logger.exception("Échec d'envoi de l'email de réinitialisation.")
