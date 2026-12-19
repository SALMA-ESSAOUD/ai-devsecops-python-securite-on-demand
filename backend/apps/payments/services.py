"""
Services du module de paiement (orchestrateur Hyperswitch, TP2).

- paiement_confirme_par_api : relit le paiement auprès de Hyperswitch et
  vérifie qu'il correspond bien à la commande (statut, montant, devise,
  commande_id) avant toute livraison. Un webhook correctement signé ne suffit
  donc pas : même avec la clé de signature volée, un faux avis de paiement
  est refusé (TP2, Q31).
- mark_commande_paid : marque la commande payée et émet le reçu (idempotent).
- demander_remboursement : remboursement par un administrateur, au plus un
  par commande, tracé dans le journal d'audit.
"""

import logging
from uuid import UUID

from django.db import IntegrityError, transaction

from apps.audit.models import ActionType, Result
from apps.audit.utils import log_action
from apps.missions.models import Commande, EtatCommande, TransitionInterdite
from apps.payments import hyperswitch_client
from apps.payments.models import Recu, Remboursement, StatutRemboursement

logger = logging.getLogger(__name__)

# Statut final d'un paiement réussi chez Hyperswitch.
STATUT_PAIEMENT_REUSSI = "succeeded"
# Statuts d'un remboursement chez Hyperswitch.
_STATUTS_REMBOURSEMENT = {
    "succeeded": StatutRemboursement.REUSSI,
    "failure": StatutRemboursement.ECHEC,
    "failed": StatutRemboursement.ECHEC,
    "transaction_failure": StatutRemboursement.ECHEC,
}


class RemboursementImpossible(Exception):
    """Commande non remboursable (non payée, déjà remboursée…)."""


def _uuid_valide(valeur) -> bool:
    try:
        UUID(str(valeur))
    except ValueError:
        return False
    return True


def client_de_la_commande(objet: dict):
    """Client de la commande citée dans ``metadata.commande_id``, ou None.

    Sert seulement à rattacher un paiement refusé au compte du client pour
    l'anti-fraude (journal d'audit) : jamais à changer l'état d'une commande.
    """
    metadata = objet.get("metadata")
    commande_id = metadata.get("commande_id") if isinstance(metadata, dict) else None
    if not commande_id or not _uuid_valide(commande_id):
        return None
    commande = Commande.objects.select_related("client").filter(pk=commande_id).first()
    return commande.client if commande else None


def paiement_confirme_par_api(payment_id: str) -> tuple[Commande, dict] | None:
    """Relit le paiement et retourne (commande, paiement) s'il est cohérent.

    Retourne None si le paiement n'est pas réussi ou ne correspond pas à une
    commande en attente de ce montant et de cette devise. Lève
    HyperswitchError si l'API est injoignable (le webhook répond alors 503
    pour que Hyperswitch réessaie plus tard).
    """
    try:
        paiement = hyperswitch_client.lire_paiement(payment_id)
    except hyperswitch_client.ObjetInconnu:
        # Paiement inconnu de Hyperswitch : faux avis, pas une panne.
        logger.warning("Paiement %s inconnu de Hyperswitch.", payment_id[:64])
        return None

    if paiement.get("status") != STATUT_PAIEMENT_REUSSI:
        logger.warning(
            "Paiement %s non réussi selon l'API : %r",
            payment_id,
            paiement.get("status"),
        )
        return None

    metadata = paiement.get("metadata") or {}
    commande_id = metadata.get("commande_id") if isinstance(metadata, dict) else None
    if not commande_id or not _uuid_valide(commande_id):
        logger.warning("Paiement %s sans commande_id valide.", payment_id)
        return None

    commande = Commande.objects.filter(pk=commande_id).first()
    if commande is None:
        logger.warning(
            "Paiement %s : commande %s introuvable.", payment_id, commande_id
        )
        return None

    if (
        paiement.get("amount") != commande.montant_centimes
        or str(paiement.get("currency", "")).lower() != commande.devise.lower()
    ):
        logger.warning(
            "Paiement %s : montant ou devise différents de la commande %s.",
            payment_id,
            commande_id,
        )
        return None
    return commande, paiement


def mark_commande_paid(commande: Commande, payment_id: str) -> None:
    """Marque une commande comme payée et émet son reçu.

    Idempotent : si la commande est déjà payée, rien n'est fait. Une
    transition refusée est loguée sans lever d'exception, pour ne pas
    provoquer de réponse 5xx (et des renvois inutiles) vers Hyperswitch.
    """
    if commande.etat == EtatCommande.PAYEE:
        return

    try:
        commande.marquer_payee()
    except TransitionInterdite as exc:
        logger.warning(
            "mark_commande_paid: transition refusée pour %s — %s", commande.pk, exc
        )
        return

    Recu.objects.get_or_create(
        commande=commande,
        defaults={
            "user": commande.client,
            "montant_centimes": commande.montant_centimes,
            "devise": commande.devise,
            "reference_paiement": payment_id,
        },
    )
    log_action(
        request=None,
        action=ActionType.PAIEMENT_CONFIRME,
        actor=None,
        target_type="commande",
        target_id=str(commande.pk),
        result=Result.SUCCES,
        detail=f"Hyperswitch {payment_id}",
    )


def demander_remboursement(
    *, commande_id, admin, motif: str, request=None
) -> Remboursement:
    """Rembourse intégralement une commande payée, au plus une fois.

    Le verrou SELECT … FOR UPDATE sur la commande sérialise deux demandes
    simultanées ; la contrainte OneToOne de Remboursement empêche dans tous
    les cas un second remboursement. Un remboursement en échec peut être
    retenté (même ligne, mise à jour).
    """
    try:
        return _rembourser(commande_id, admin, motif, request)
    except RemboursementImpossible as exc:
        # Journalisé hors de la transaction annulée, pour garder la trace.
        log_action(
            request=request,
            action=ActionType.REMBOURSEMENT,
            actor=admin,
            target_type="commande",
            target_id=str(commande_id),
            result=Result.ECHEC,
            detail=f"Refusé : {exc}",
        )
        raise


def _rembourser(commande_id, admin, motif, request) -> Remboursement:
    with transaction.atomic():
        commande = Commande.objects.select_for_update().get(pk=commande_id)
        recu = Recu.objects.filter(commande=commande).first()
        if recu is None:
            raise RemboursementImpossible("Cette commande n'a pas été payée.")

        remboursement = Remboursement.objects.filter(commande=commande).first()
        if (
            remboursement is not None
            and remboursement.statut != StatutRemboursement.ECHEC
        ):
            raise RemboursementImpossible("Cette commande a déjà été remboursée.")

        try:
            if remboursement is None:
                remboursement = Remboursement.objects.create(
                    commande=commande,
                    montant_centimes=recu.montant_centimes,
                    devise=recu.devise,
                    motif=motif,
                    demande_par=admin,
                )
            else:
                remboursement.statut = StatutRemboursement.EN_COURS
                remboursement.motif = motif
                remboursement.demande_par = admin
                remboursement.save()
        except IntegrityError as exc:  # pragma: no cover - protégé par le verrou
            raise RemboursementImpossible(
                "Cette commande a déjà été remboursée."
            ) from exc

        erreur = None
        try:
            reponse = hyperswitch_client.rembourser(
                payment_id=recu.reference_paiement,
                montant_centimes=recu.montant_centimes,
                motif=motif,
            )
        except hyperswitch_client.HyperswitchError as exc:
            # On sort du bloc atomique sans lever d'exception, sinon l'état
            # ECHEC et la trace d'audit seraient annulés avec la transaction.
            erreur = exc
            remboursement.statut = StatutRemboursement.ECHEC
            remboursement.save(update_fields=["statut", "maj_le"])
        else:
            remboursement.reference_remboursement = str(reponse.get("refund_id", ""))[
                :255
            ]
            remboursement.statut = _STATUTS_REMBOURSEMENT.get(
                reponse.get("status"), StatutRemboursement.EN_COURS
            )
            remboursement.save(
                update_fields=["reference_remboursement", "statut", "maj_le"]
            )

    if erreur is not None:
        log_action(
            request=request,
            action=ActionType.REMBOURSEMENT,
            actor=admin,
            target_type="commande",
            target_id=str(commande_id),
            result=Result.ECHEC,
            detail="Refus ou panne de Hyperswitch",
        )
        raise erreur

    log_action(
        request=request,
        action=ActionType.REMBOURSEMENT,
        actor=admin,
        target_type="commande",
        target_id=str(commande_id),
        result=Result.SUCCES,
        detail=f"{remboursement.reference_remboursement} ({remboursement.statut})",
    )
    return remboursement


def maj_remboursement_depuis_webhook(refund: dict) -> None:
    """Met à jour le statut d'un remboursement après un webhook signé.

    Comme pour les paiements, le corps du webhook ne fait pas foi : le statut
    est relu par l'API Hyperswitch (sinon, avec la clé de signature volée, un
    remboursement réussi pourrait être déclaré en échec puis redemandé).
    Lève HyperswitchError si l'API est injoignable (le webhook répond 503).
    """
    refund_id = refund.get("refund_id")
    if not isinstance(refund_id, str) or not refund_id:
        return
    if not Remboursement.objects.filter(reference_remboursement=refund_id).exists():
        return
    try:
        lu = hyperswitch_client.lire_remboursement(refund_id)
    except hyperswitch_client.ObjetInconnu:
        logger.warning("Remboursement %s inconnu de Hyperswitch.", refund_id[:64])
        return
    statut = _STATUTS_REMBOURSEMENT.get(lu.get("status"))
    if statut is None or lu.get("refund_id", refund_id) != refund_id:
        return
    Remboursement.objects.filter(reference_remboursement=refund_id).update(
        statut=statut
    )
