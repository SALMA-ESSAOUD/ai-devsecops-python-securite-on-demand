"""
Contrôles anti-fraude du paiement, côté application (T23).

Hyperswitch bloque déjà une carte après 3 essais depuis la même IP
(``card_testing_guard_config``). Ces contrôles ajoutent une limite par
**compte client**, que changer d'IP ou de carte ne contourne pas :

- au plus ``TENTATIVES_MAX`` créations de paiement par client sur
  ``FENETRE_TENTATIVES`` (robot qui enchaîne les paiements) ;
- après ``ECHECS_MAX`` paiements refusés sur ``FENETRE_ECHECS``, le client
  ne peut plus créer de paiement jusqu'à la fin de la fenêtre (test de
  cartes volées sur un compte, même lentement).

Les compteurs reposent sur le journal d'audit (table partagée entre tous
les processus gunicorn), pas sur un cache local à un processus.
"""
from datetime import timedelta

from django.utils import timezone

from apps.audit.models import ActionType, AuditLog, Result

TENTATIVES_MAX = 10
FENETRE_TENTATIVES = timedelta(hours=1)
ECHECS_MAX = 5
FENETRE_ECHECS = timedelta(hours=24)

RAISON_TENTATIVES = "trop_de_tentatives"
RAISON_ECHECS = "trop_d_echecs"


def _compter(user, fenetre: timedelta, **filtres) -> int:
    return AuditLog.objects.filter(
        actor=user, created_at__gte=timezone.now() - fenetre, **filtres
    ).count()


def raison_du_refus(user) -> tuple[str, timedelta] | None:
    """Renvoie (raison, durée d'attente) si le client doit être bloqué."""
    # Paiements refusés par Hyperswitch et rattachés au client par le webhook.
    echecs = _compter(user, FENETRE_ECHECS, action=ActionType.PAIEMENT_ECHEC)
    if echecs >= ECHECS_MAX:
        return RAISON_ECHECS, FENETRE_ECHECS
    # Paiements réellement créés (les refus anti-fraude ne comptent pas).
    tentatives = _compter(
        user,
        FENETRE_TENTATIVES,
        action=ActionType.PAIEMENT_INITIE,
        result=Result.SUCCES,
    )
    if tentatives >= TENTATIVES_MAX:
        return RAISON_TENTATIVES, FENETRE_TENTATIVES
    return None
