"""
Client minimal de l'API REST Hyperswitch (TP2, remplace stripe_client).

Le serveur du marchand dialogue avec l'orchestrateur par une API protégée par
la clé secrète (en-tête ``api-key``). Règles appliquées ici :

- la clé n'est lue que dans les settings, jamais écrite dans un log ;
- aucun numéro de carte ne transite par ce module : les données de carte
  vont directement du navigateur au SDK Hyperswitch (iframe, SAQ A) ;
- délai d'attente sur chaque appel, et toute erreur réseau ou réponse non
  2xx devient une ``HyperswitchError`` au message neutre (pas de corps de
  réponse renvoyé au client) ;
- les identifiants placés dans une URL sont contrôlés par une liste blanche
  de caractères (pas d'injection de chemin).
- aucune redirection n'est suivie (ASVS V15.3.2) : une réponse 3xx enverrait
  sinon la clé API vers l'adresse choisie par celui qui répond ; elle devient
  une ``HyperswitchError`` comme toute réponse non 2xx.
"""
import logging
import re

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

# payment_id (pay_…) et refund_id (ref_…) : lettres, chiffres, _ et -.
_IDENTIFIANT = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class HyperswitchError(Exception):
    """Échec d'un appel à l'API Hyperswitch (réseau, refus, réponse invalide)."""


class ObjetInconnu(HyperswitchError):
    """Paiement ou remboursement que Hyperswitch ne connaît pas (404), ou
    identifiant hors liste blanche : ce n'est pas une panne, inutile de réessayer."""


def _url(chemin: str) -> str:
    base = settings.HYPERSWITCH_BASE_URL.rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise HyperswitchError("HYPERSWITCH_BASE_URL invalide.")
    return f"{base}{chemin}"


def _identifiant(valeur: str) -> str:
    if not isinstance(valeur, str) or not _IDENTIFIANT.match(valeur):
        raise ObjetInconnu("Identifiant Hyperswitch invalide.")
    return valeur


def _appel(methode: str, chemin: str, corps: dict | None = None) -> dict:
    if not settings.HYPERSWITCH_API_KEY:
        raise HyperswitchError("Paiement non configuré (HYPERSWITCH_API_KEY).")
    try:
        reponse = requests.request(
            methode,
            _url(chemin),
            json=corps,
            headers={
                "api-key": settings.HYPERSWITCH_API_KEY,
                "Accept": "application/json",
            },
            timeout=settings.HYPERSWITCH_TIMEOUT_SECONDES,
            allow_redirects=False,
        )
    except requests.RequestException as exc:
        logger.warning("Hyperswitch injoignable (%s %s) : %s", methode, chemin,
                       type(exc).__name__)
        raise HyperswitchError("Service de paiement injoignable.") from exc

    if reponse.status_code == 404:
        logger.warning("Hyperswitch %s %s -> HTTP 404", methode, chemin)
        raise ObjetInconnu("Objet inconnu du service de paiement.")
    if not 200 <= reponse.status_code < 300:
        # Le corps peut contenir des détails internes : journal serveur seulement.
        logger.warning("Hyperswitch %s %s -> HTTP %s", methode, chemin,
                       reponse.status_code)
        raise HyperswitchError(f"Refus du service de paiement ({reponse.status_code}).")
    try:
        donnees = reponse.json()
    except ValueError as exc:
        raise HyperswitchError("Réponse du service de paiement illisible.") from exc
    if not isinstance(donnees, dict):
        raise HyperswitchError("Réponse du service de paiement inattendue.")
    return donnees


def creer_paiement(
    *, montant_centimes: int, devise: str, commande_id: str
) -> dict:
    """POST /payments sans confirmation : le client confirme ensuite dans le SDK.

    Le montant est exprimé dans la plus petite unité de la devise (35000 pour
    350,00 MAD, TP2 Q10). ``metadata.commande_id`` relie le paiement à la
    commande ; le webhook le relit pour savoir quelle commande marquer payée.
    """
    corps = {
        "amount": montant_centimes,
        "currency": devise.upper(),
        "confirm": False,
        "capture_method": "automatic",
        "merchant_order_reference_id": commande_id,
        "metadata": {"commande_id": commande_id},
    }
    if settings.HYPERSWITCH_PROFILE_ID:
        corps["profile_id"] = settings.HYPERSWITCH_PROFILE_ID
    return _appel("POST", "/payments", corps)


def lire_paiement(payment_id: str) -> dict:
    """GET /payments/{id} : source de vérité sur le statut d'un paiement."""
    return _appel("GET", f"/payments/{_identifiant(payment_id)}")


def lire_remboursement(refund_id: str) -> dict:
    """GET /refunds/{id} : source de vérité sur le statut d'un remboursement."""
    return _appel("GET", f"/refunds/{_identifiant(refund_id)}")


def rembourser(*, payment_id: str, montant_centimes: int, motif: str) -> dict:
    """POST /refunds : remboursement (total ou partiel) d'un paiement réussi."""
    return _appel(
        "POST",
        "/refunds",
        {
            "payment_id": _identifiant(payment_id),
            "amount": montant_centimes,
            "reason": motif[:255],
        },
    )
