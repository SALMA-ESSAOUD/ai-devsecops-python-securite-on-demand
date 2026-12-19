"""
Modèle Commande — commande d'une prestation et suivi de mission
(EF-08, EF-09, EF-14).

Contrat d'interface partagé (P3, livré en début de projet) :

- clé primaire UUID, non énumérable (T07, API1 BOLA) ;
- ``client`` et ``offre`` en PROTECT : l'historique n'est jamais perdu ;
- ``montant_centimes`` et ``devise`` sont **copiés depuis l'offre côté
  serveur** à la création (EF-14, T09, T17). Aucun montant fourni par le
  client n'est accepté et le prix reste figé si l'offre change ensuite ;
- les champs contractuels (client, offre, montant, devise, périmètre) sont
  **immuables** après création : ``save()`` refuse toute modification ;
- l'``etat`` ne change **jamais** par ``save()`` ni par un serializer
  (T05) : uniquement via ``marquer_payee()`` (webhook Hyperswitch signé, P2) ou
  ``changer_etat()`` (administrateur, EF-09), qui appliquent une machine
  à états stricte ;
- chaque transition est un UPDATE conditionnel (« compare-and-swap ») sur
  l'état courant en base : deux requêtes concurrentes ne peuvent pas
  appliquer deux fois la même transition ni sauter une étape (pas de TOCTOU) ;
- le périmètre déclaré est validé par liste blanche (domaine ou adresse IP),
  ce qui bloque l'injection et le XSS stocké dans ce champ (A05).

Utilisation pour les autres modules :

    commande = Commande.objects.creer(client=user, offre=offre,
                                      perimetre_type="domaine",
                                      perimetre_valeur="exemple-fictif.com")
    commande.marquer_payee(request=None)          # P2, webhook vérifié
    commande.changer_etat(EtatCommande.EN_COURS,  # P3, vue admin
                          acteur=admin, request=request)
"""

import ipaddress
import re
import uuid
from typing import ClassVar

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models, transaction
from django.utils import timezone

from apps.audit.models import ActionType, Result
from apps.audit.utils import log_action
from apps.catalogue.models import Offre

# ── États et machine à états ──────────────────────────────────────────────────


class EtatCommande(models.TextChoices):
    EN_ATTENTE_PAIEMENT = "en_attente_paiement", "En attente de paiement"
    PAYEE = "payee", "Payée"
    EN_COURS = "en_cours", "En cours"
    LIVREE = "livree", "Livrée"
    CLOTUREE = "cloturee", "Clôturée"


# Seule transition réservée au webhook de paiement signé (EF-15).
TRANSITION_PAIEMENT = (EtatCommande.EN_ATTENTE_PAIEMENT, EtatCommande.PAYEE)

# Livraison : uniquement par le dépôt du rapport (EF-10), jamais par une
# simple transition. Garantit l'invariant « livrée ⇔ rapport présent ».
TRANSITION_LIVRAISON = (EtatCommande.EN_COURS, EtatCommande.LIVREE)

# Transitions directes autorisées à l'administrateur (EF-09). Toute autre
# transition, y compris un retour en arrière, est refusée.
TRANSITIONS_ADMIN: dict[str, str] = {
    EtatCommande.PAYEE: EtatCommande.EN_COURS,
    EtatCommande.LIVREE: EtatCommande.CLOTUREE,
}

# Horodatage renseigné à l'entrée dans chaque état.
_HORODATAGE_ETAT = {
    EtatCommande.PAYEE: "payee_le",
    EtatCommande.EN_COURS: "demarree_le",
    EtatCommande.LIVREE: "livree_le",
    EtatCommande.CLOTUREE: "cloturee_le",
}


class TransitionInterdite(ValidationError):
    """La transition demandée n'est pas permise depuis l'état courant."""


# ── Validation du périmètre (liste blanche) ───────────────────────────────────


class TypePerimetre(models.TextChoices):
    DOMAINE = "domaine", "Nom de domaine"
    ADRESSE_IP = "adresse_ip", "Adresse IP"


PERIMETRE_MAX = 253  # longueur maximale d'un nom de domaine (RFC 1035)

# Nom d'hôte RFC 1123 en ASCII : étiquettes de 1 à 63 caractères
# [a-z0-9-], sans tiret en début ni en fin, au moins deux étiquettes,
# TLD alphabétique. Ancré avec \A et \Z (pas de saut de ligne accepté).
_DOMAINE_RE = re.compile(
    r"\A(?=.{4,253}\Z)"
    r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"[a-z]{2,63}\Z"
)


def valider_domaine(valeur: str) -> str:
    valeur = valeur.strip().lower().rstrip(".")
    if not _DOMAINE_RE.match(valeur):
        raise ValidationError(
            "Nom de domaine invalide.", code="perimetre_domaine_invalide"
        )
    if valeur == "localhost" or valeur.endswith((".localhost", ".local", ".internal")):
        raise ValidationError(
            "Ce domaine n'est pas un périmètre autorisé.",
            code="perimetre_domaine_interdit",
        )
    return valeur


def valider_adresse_ip(valeur: str) -> str:
    try:
        ip = ipaddress.ip_address(valeur.strip())
    except ValueError as exc:
        raise ValidationError(
            "Adresse IP invalide.", code="perimetre_ip_invalide"
        ) from exc
    # Adresses qui ne désignent pas une cible externe légitime.
    if (
        ip.is_loopback
        or ip.is_unspecified
        or ip.is_multicast
        or ip.is_link_local
        or ip.is_reserved
    ):
        raise ValidationError(
            "Cette adresse IP n'est pas un périmètre autorisé.",
            code="perimetre_ip_interdite",
        )
    return ip.compressed


_VALIDATEURS_PERIMETRE = {
    TypePerimetre.DOMAINE: valider_domaine,
    TypePerimetre.ADRESSE_IP: valider_adresse_ip,
}


def normaliser_perimetre(perimetre_type: str, perimetre_valeur: str) -> str:
    """Valide et normalise un périmètre ; lève ValidationError sinon."""
    if perimetre_type not in _VALIDATEURS_PERIMETRE:
        raise ValidationError(
            "Type de périmètre inconnu.", code="perimetre_type_invalide"
        )
    if not isinstance(perimetre_valeur, str) or not perimetre_valeur.strip():
        raise ValidationError("Le périmètre est obligatoire.", code="perimetre_vide")
    if len(perimetre_valeur) > PERIMETRE_MAX:
        raise ValidationError("Périmètre trop long.", code="perimetre_trop_long")
    # Caractères de contrôle (CR, LF, NUL, tabulation...) refusés et non
    # simplement retirés : ils signalent une tentative d'injection
    # (en-têtes, journaux, CSV) et ne figurent dans aucun périmètre légitime.
    if any(ord(c) < 32 or ord(c) == 127 for c in perimetre_valeur):
        raise ValidationError(
            "Caractère non autorisé dans le périmètre.",
            code="perimetre_caractere_controle",
        )
    return _VALIDATEURS_PERIMETRE[perimetre_type](perimetre_valeur)


# ── Modèle ────────────────────────────────────────────────────────────────────

# Quota anti-abus (API6, risque R3) : nombre maximal de commandes non payées
# simultanées par client. Empêche le remplissage massif de la base et la
# création en rafale de paiements chez Hyperswitch.
MAX_COMMANDES_EN_ATTENTE = 5


class QuotaDepasse(ValidationError):
    """Le client a atteint le nombre maximal de commandes non payées."""


# Champs fixés à la création et jamais modifiables ensuite.
CHAMPS_IMMUABLES = (
    "client_id",
    "offre_id",
    "montant_centimes",
    "devise",
    "perimetre_type",
    "perimetre_valeur",
)


class CommandeQuerySet(models.QuerySet):
    def du_client(self, user):
        """Filtrage par propriétaire, à utiliser dans toutes les vues client
        (API1 BOLA, T11). Un utilisateur non authentifié ne voit rien."""
        if user is None or not getattr(user, "is_authenticated", False):
            return self.none()
        return self.filter(client=user)

    def delete(self):
        # Même règle que Commande.delete() pour les suppressions en masse.
        raise PermissionDenied("Les commandes ne peuvent pas être supprimées.")


class CommandeManager(models.Manager.from_queryset(CommandeQuerySet)):
    def creer(self, *, client, offre, perimetre_type, perimetre_valeur, request=None):
        """Seul point de création d'une commande.

        Le montant est lu sur l'offre en base (verrouillée le temps de la
        transaction), jamais reçu du client. L'offre doit être active et le
        client ne doit pas dépasser MAX_COMMANDES_EN_ATTENTE.
        """
        if client is None or not getattr(client, "is_authenticated", False):
            raise PermissionDenied("Authentification requise.")
        if not getattr(client, "is_active", False):
            raise PermissionDenied("Compte désactivé.")

        valeur = normaliser_perimetre(perimetre_type, perimetre_valeur)

        with transaction.atomic():
            # Verrou sur la ligne du client : deux créations simultanées
            # du même client sont sérialisées, le quota ne peut pas être
            # contourné par des requêtes parallèles. Ordre des verrous
            # constant (client puis offre) pour éviter les interblocages.
            type(client).objects.select_for_update().only("pk").get(pk=client.pk)
            en_attente = self.filter(
                client=client, etat=EtatCommande.EN_ATTENTE_PAIEMENT
            ).count()
            if en_attente >= MAX_COMMANDES_EN_ATTENTE:
                raise QuotaDepasse(
                    "Trop de commandes en attente de paiement.",
                    code="quota_commandes",
                )

            # Relecture verrouillée : le prix et le statut actif font foi
            # en base, pas dans l'objet éventuellement périmé reçu en argument.
            try:
                offre_db = Offre.objects.select_for_update().get(pk=offre.pk)
            except Offre.DoesNotExist as exc:
                raise ValidationError(
                    "Offre introuvable.", code="offre_inconnue"
                ) from exc
            if not offre_db.active:
                raise ValidationError(
                    "Cette offre n'est plus disponible.", code="offre_inactive"
                )

            commande = self.model(
                client=client,
                offre=offre_db,
                montant_centimes=offre_db.prix_centimes,
                devise=offre_db.devise,
                perimetre_type=perimetre_type,
                perimetre_valeur=valeur,
            )
            commande.full_clean()
            commande.save(force_insert=True)

        log_action(
            request=request,
            action=ActionType.COMMANDE_CREEE,
            actor=client,
            target_type="commande",
            target_id=str(commande.pk),
            result=Result.SUCCES,
            detail=f"offre:{offre_db.slug}",
        )
        return commande


class Commande(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="commandes",
        editable=False,
    )
    offre = models.ForeignKey(
        Offre,
        on_delete=models.PROTECT,
        related_name="commandes",
        editable=False,
    )
    montant_centimes = models.PositiveIntegerField(editable=False)
    devise = models.CharField(max_length=3, editable=False)
    perimetre_type = models.CharField(max_length=16, choices=TypePerimetre.choices)
    perimetre_valeur = models.CharField(max_length=PERIMETRE_MAX)
    etat = models.CharField(
        max_length=24,
        choices=EtatCommande.choices,
        default=EtatCommande.EN_ATTENTE_PAIEMENT,
        db_index=True,
        editable=False,
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    payee_le = models.DateTimeField(null=True, blank=True, editable=False)
    demarree_le = models.DateTimeField(null=True, blank=True, editable=False)
    livree_le = models.DateTimeField(null=True, blank=True, editable=False)
    cloturee_le = models.DateTimeField(null=True, blank=True, editable=False)

    objects = CommandeManager()

    class Meta:
        ordering: ClassVar[list[str]] = ["-created_at"]
        verbose_name = "commande"
        verbose_name_plural = "commandes"
        indexes: ClassVar[list] = [
            models.Index(fields=["client", "-created_at"], name="commande_client_date"),
        ]
        constraints: ClassVar[list] = [
            models.CheckConstraint(
                condition=models.Q(montant_centimes__gt=0),
                name="commande_montant_positif",
            ),
            models.CheckConstraint(
                condition=models.Q(etat__in=EtatCommande.values),
                name="commande_etat_valide",
            ),
            models.CheckConstraint(
                condition=models.Q(perimetre_type__in=TypePerimetre.values),
                name="commande_perimetre_type_valide",
            ),
        ]

    # ── Intégrité ────────────────────────────────────────────────────────────

    def clean(self):
        super().clean()
        if self.perimetre_type and self.perimetre_valeur:
            self.perimetre_valeur = normaliser_perimetre(
                self.perimetre_type, self.perimetre_valeur
            )

    def save(self, *args, **kwargs):
        if not self._state.adding:
            self._refuser_modification_protegee()
        super().save(*args, **kwargs)

    def _refuser_modification_protegee(self):
        try:
            original = Commande.objects.only(*CHAMPS_IMMUABLES, "etat").get(pk=self.pk)
        except Commande.DoesNotExist:
            return
        modifies = [
            c for c in CHAMPS_IMMUABLES if getattr(self, c) != getattr(original, c)
        ]
        if modifies:
            raise ValidationError(
                f"Champs non modifiables après création : {', '.join(modifies)}.",
                code="champ_immuable",
            )
        if self.etat != original.etat:
            raise ValidationError(
                "L'état ne se modifie que par une transition contrôlée.",
                code="etat_protege",
            )

    def delete(self, *args, **kwargs):
        # Une commande est une pièce comptable et une trace d'audit.
        raise PermissionDenied("Une commande ne peut pas être supprimée.")

    # ── Transitions ──────────────────────────────────────────────────────────

    def _appliquer_transition(self, depuis: str, vers: str) -> None:
        """UPDATE conditionnel : n'aboutit que si l'état en base est toujours
        ``depuis``. Sinon (concurrence, rejeu), lève TransitionInterdite."""
        maintenant = timezone.now()
        valeurs = {
            "etat": vers,
            "updated_at": maintenant,
            _HORODATAGE_ETAT[vers]: maintenant,
        }
        nb = Commande.objects.filter(pk=self.pk, etat=depuis).update(**valeurs)
        if nb != 1:
            raise TransitionInterdite(
                "Transition refusée : l'état de la commande a changé.",
                code="transition_concurrente",
            )
        for champ, valeur in valeurs.items():
            setattr(self, champ, valeur)

    def marquer_payee(self, *, request=None) -> None:
        """À appeler **uniquement** par le traitement d'un webhook Hyperswitch dont
        la signature a été vérifiée et l'événement dédupliqué (EF-15, EF-16)."""
        depuis, vers = TRANSITION_PAIEMENT
        self._appliquer_transition(depuis, vers)
        log_action(
            request=request,
            action=ActionType.ETAT_MISSION,
            actor=None,
            target_type="commande",
            target_id=str(self.pk),
            result=Result.SUCCES,
            detail=f"{depuis} -> {vers} (webhook)",
        )

    @staticmethod
    def _est_admin_actif(acteur) -> bool:
        return bool(
            acteur is not None
            and getattr(acteur, "is_authenticated", False)
            and getattr(acteur, "is_active", False)
            and getattr(acteur, "is_admin", False)
        )

    def _exiger_admin(self, acteur, depuis, vers, request):
        if not self._est_admin_actif(acteur):
            self._journaliser_refus(acteur, depuis, vers, request, "non autorisé")
            raise PermissionDenied(
                "Seul un administrateur peut faire évoluer une mission."
            )

    def marquer_livree(self, *, acteur, request=None) -> None:
        """À appeler **uniquement** par le dépôt du rapport, dans la même
        transaction que sa création (apps.rapports.services)."""
        depuis, vers = TRANSITION_LIVRAISON
        self._exiger_admin(acteur, self.etat, vers, request)
        if not Commande.objects.filter(pk=self.pk, rapport__isnull=False).exists():
            self._journaliser_refus(acteur, self.etat, vers, request, "sans rapport")
            raise TransitionInterdite(
                "Une mission ne peut être livrée sans rapport.",
                code="rapport_manquant",
            )
        self._appliquer_transition(depuis, vers)
        log_action(
            request=request,
            action=ActionType.ETAT_MISSION,
            actor=acteur,
            target_type="commande",
            target_id=str(self.pk),
            result=Result.SUCCES,
            detail=f"{depuis} -> {vers} (dépôt du rapport)",
        )

    def changer_etat(self, nouvel_etat: str, *, acteur, request=None) -> None:
        """Transition déclenchée par un administrateur (EF-09)."""
        depuis = self.etat
        self._exiger_admin(acteur, depuis, nouvel_etat, request)
        if TRANSITIONS_ADMIN.get(depuis) != nouvel_etat:
            self._journaliser_refus(
                acteur, depuis, nouvel_etat, request, "transition invalide"
            )
            raise TransitionInterdite(
                "Transition non autorisée depuis l'état courant.",
                code="transition_invalide",
            )
        self._appliquer_transition(depuis, nouvel_etat)
        log_action(
            request=request,
            action=ActionType.ETAT_MISSION,
            actor=acteur,
            target_type="commande",
            target_id=str(self.pk),
            result=Result.SUCCES,
            detail=f"{depuis} -> {nouvel_etat}",
        )

    def _journaliser_refus(self, acteur, depuis, vers, request, motif):
        log_action(
            request=request,
            action=ActionType.ETAT_MISSION,
            actor=acteur if getattr(acteur, "is_authenticated", False) else None,
            target_type="commande",
            target_id=str(self.pk),
            result=Result.ECHEC,
            detail=f"{depuis} -> {vers} refusé ({motif})"[:255],
        )

    def __str__(self):
        return f"Commande {self.pk} — {self.get_etat_display()}"
