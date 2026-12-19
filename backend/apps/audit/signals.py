"""
Signaux Django pour journaliser automatiquement les connexions et échecs.

user_logged_in  → ActionType.CONNEXION   (succès)
user_login_failed → ActionType.ECHEC_CONNEXION (échec, acteur anonyme)

Note : Django n'émet user_logged_in que si l'authentification réussit.
SimpleJWT n'utilise pas django.contrib.auth.login(), donc ces signaux
ne se déclenchent pas sur les endpoints JWT. Les vues JWT appellent
log_action() directement (cf. apps/auth/views.py).
Ces signaux couvrent le cas où django.contrib.auth serait utilisé
(admin Django, scripts de gestion, etc.).
"""
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.dispatch import receiver

from .models import ActionType, Result
from .utils import log_action


@receiver(user_logged_in)
def on_user_logged_in(sender, request, user, **kwargs):
    log_action(
        request=request,
        action=ActionType.CONNEXION,
        actor=user,
        target_type="utilisateur",
        target_id=str(user.pk),
        result=Result.SUCCES,
    )


@receiver(user_login_failed)
def on_user_login_failed(sender, request, credentials, **kwargs):
    log_action(
        request=request,
        action=ActionType.ECHEC_CONNEXION,
        actor=None,
        target_type="email",
        # USERNAME_FIELD est "email" : SimpleJWT passe donc l'identifiant sous
        # la clé "email" (l'admin Django sous "username").
        target_id=str(
            credentials.get("email") or credentials.get("username") or ""
        ).strip().lower()[:128],
        result=Result.ECHEC,
    )
