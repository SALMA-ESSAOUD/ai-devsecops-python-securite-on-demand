"""
E-mails liés au compte : réinitialisation du mot de passe (EF-05) et changement
d'adresse (EF-06).

Le serveur SMTP est celui des alertes (ALERTES_SMTP_*, voir settings/base.py).
Sans lui, le message est affiché dans les logs en développement.

L'envoi se fait en arrière-plan : attendre le serveur SMTP rallongerait la
réponse et révélerait que le compte existe.
"""
import logging
from threading import Thread

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def _envoyer(sujet: str, texte: str, destinataire: str) -> None:
    try:
        send_mail(
            subject=f"{sujet} — SecOnDemand",
            message=f"Bonjour,\n\n{texte}\n\nL'équipe SecOnDemand",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[destinataire],
        )
    except Exception as exc:
        # Type seulement : le message d'une erreur SMTP peut citer l'adresse.
        logger.error("Échec d'envoi d'un e-mail de compte : %s", type(exc).__name__)


def _envoyer_en_arriere_plan(*args) -> None:
    Thread(target=_envoyer, args=args, daemon=True).start()


def send_reset_email(user, token: str) -> None:
    """Envoie le lien de réinitialisation du mot de passe."""
    # Jeton dans le fragment (#) : le navigateur ne l'envoie pas au serveur, il
    # n'apparaît donc ni dans les journaux nginx ni dans l'en-tête Referer.
    lien = (
        f"{settings.FRONTEND_URL}/reinitialisation/confirmer"
        f"#token={token}&uid={user.pk}"
    )
    _envoyer_en_arriere_plan(
        "Réinitialisation de votre mot de passe",
        "Cliquez sur le lien ci-dessous pour réinitialiser votre mot de passe.\n"
        f"Ce lien est valable 15 minutes.\n\n{lien}\n\n"
        "Si vous n'avez pas demandé cette réinitialisation, ignorez cet e-mail.",
        user.email,
    )


def envoyer_confirmation_email(nouvel_email: str, jeton: str) -> None:
    """Envoie à la nouvelle adresse le lien qui confirme le changement."""
    lien = f"{settings.FRONTEND_URL}/profil/email/confirmer#jeton={jeton}"
    _envoyer_en_arriere_plan(
        "Confirmez votre nouvelle adresse e-mail",
        "Cliquez sur le lien ci-dessous pour utiliser cette adresse avec votre "
        f"compte.\nCe lien est valable 15 minutes.\n\n{lien}\n\n"
        "Si vous n'avez rien demandé, ignorez cet e-mail.",
        nouvel_email,
    )


def prevenir_ancienne_adresse(ancien_email: str) -> None:
    """Prévient l'ancienne adresse : seul signal si le compte a été volé."""
    _envoyer_en_arriere_plan(
        "Votre adresse e-mail a été modifiée",
        "L'adresse e-mail de votre compte vient d'être remplacée. Cette adresse "
        "ne permet plus de se connecter.\n\n"
        "Si vous n'êtes pas à l'origine de ce changement, contactez-nous "
        "immédiatement.",
        ancien_email,
    )
