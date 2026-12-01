"""
Utilitaire log_action() — point d'entrée unique pour écrire dans le journal.

Toutes les apps (auth, paiements, missions, rapports) appellent cette fonction.
Elle est volontairement silencieuse en cas d'erreur d'écriture pour ne pas
bloquer une transaction métier à cause d'un problème de log.

Usage :
    from apps.audit.utils import log_action
    from apps.audit.models import ActionType, Result

    log_action(
        request=request,
        action=ActionType.CONNEXION,
        actor=user,          # None si anonyme
        target_type="utilisateur",
        target_id=str(user.id),
        result=Result.SUCCES,
        detail="",
    )
"""
import logging

from .models import ActionType, AuditLog, Result

logger = logging.getLogger(__name__)


def get_client_ip(request):
    """Extrait l'IP réelle derrière un reverse proxy."""
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_action(
    request,
    action: str,
    actor=None,
    target_type: str = "",
    target_id: str = "",
    result: str = Result.SUCCES,
    detail: str = "",
) -> None:
    """
    Crée une entrée dans le journal d'audit.
    Ne lève jamais d'exception vers l'appelant.
    """
    try:
        AuditLog.objects.create(
            actor=actor,
            action=action,
            target_type=target_type,
            target_id=target_id,
            ip_address=get_client_ip(request) if request else None,
            result=result,
            detail=detail[:255],
        )
    except Exception:
        logger.exception("Impossible d'écrire dans le journal d'audit.")


__all__ = ["ActionType", "Result", "get_client_ip", "log_action"]
