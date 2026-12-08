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
import ipaddress
import logging

from django.conf import settings

from .metrics import payment_total, report_download_total
from .models import ActionType, AuditLog, Result

logger = logging.getLogger(__name__)


def get_client_ip(request):
    """Extrait l'IP du client derrière ``NUM_PROXIES`` reverse proxies.

    La PREMIÈRE valeur de X-Forwarded-For est fournie par le client et peut
    être falsifiée. On prend celle ajoutée par notre propre proxy : la
    ``NUM_PROXIES``-ième en partant de la fin (même règle que DRF). Une
    valeur qui n'est pas une adresse IP est ignorée.
    """
    nb_proxies = getattr(settings, "NUM_PROXIES", 1)
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if nb_proxies and x_forwarded_for:
        adresses = [a.strip() for a in x_forwarded_for.split(",")]
        candidate = adresses[-min(nb_proxies, len(adresses))]
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            pass
    return request.META.get("REMOTE_ADDR")


# Métriques Prometheus alimentées par le journal : toute action journalisée
# par n'importe quelle app est aussi comptée, sans code en double.
# (Les connexions sont comptées directement dans les vues d'auth.)
_METRIQUES_PAIEMENT = {
    ActionType.PAIEMENT_CONFIRME: "confirme",
    ActionType.PAIEMENT_ECHEC: "echec",
}


def _compter(action: str, result: str) -> None:
    if action in _METRIQUES_PAIEMENT:
        payment_total.labels(result=_METRIQUES_PAIEMENT[action]).inc()
    elif action == ActionType.RAPPORT_TELECHARGE and result == Result.SUCCES:
        report_download_total.inc()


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
    try:
        _compter(action, result)
    except Exception:  # une métrique ne doit jamais casser une requête
        logger.exception("Impossible de mettre à jour les métriques.")


__all__ = ["ActionType", "Result", "get_client_ip", "log_action"]
