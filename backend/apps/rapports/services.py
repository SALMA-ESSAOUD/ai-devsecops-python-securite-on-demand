"""
Dépôt et lecture des rapports (EF-10, EF-11, ENF-S08).

deposer_rapport() : valide le PDF, le chiffre, l'écrit sous un nom aléatoire,
crée le Rapport et passe la commande à « livrée », le tout dans une seule
transaction. En cas d'échec après l'écriture, le fichier est supprimé.

lire_rapport() : relit le fichier, le déchiffre (authentification GCM) et
vérifie l'empreinte SHA-256 enregistrée au dépôt avant tout envoi.
"""

import logging
import uuid
from dataclasses import dataclass, field

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.db import IntegrityError, transaction

from apps.audit.models import ActionType, Result
from apps.audit.utils import log_action
from apps.missions.models import Commande, EtatCommande

from . import chiffrement
from .models import Rapport
from .validation import valider_pdf

logger = logging.getLogger(__name__)


class DepotImpossible(Exception):
    """La commande n'est pas dans un état permettant le dépôt."""


class RapportCorrompu(Exception):
    """Le fichier stocké ne correspond plus au rapport déposé."""


def stockage() -> FileSystemStorage:
    # Instancié à chaque appel : suit les réglages (tests, rotation de
    # répertoire). Permissions restrictives : lecture par le seul service.
    return FileSystemStorage(
        location=settings.RAPPORTS_STOCKAGE_DIR,
        base_url=None,
        file_permissions_mode=0o600,
        directory_permissions_mode=0o700,
    )


def deposer_rapport(*, commande_id, fichier, acteur, request=None) -> Rapport:
    if not Commande._est_admin_actif(acteur):
        raise PermissionDenied("Seul un administrateur peut déposer un rapport.")

    contenu = valider_pdf(fichier)  # avant tout verrou ni écriture
    rapport_id = uuid.uuid4()
    chiffre = chiffrement.chiffrer(contenu, str(rapport_id))
    nom = f"{rapport_id.hex}.enc"
    store = stockage()
    ecrit = None

    try:
        with transaction.atomic():
            commande = Commande.objects.select_for_update().get(pk=commande_id)
            if commande.etat != EtatCommande.EN_COURS:
                raise DepotImpossible("La mission n'est pas en cours.")
            if Rapport.objects.filter(commande=commande).exists():
                raise DepotImpossible("Un rapport a déjà été déposé.")

            ecrit = store.save(nom, ContentFile(chiffre.donnees))
            if ecrit != nom:  # le stockage ne doit jamais renommer
                raise RuntimeError("Nom de stockage inattendu.")
            rapport = Rapport(
                id=rapport_id,
                commande=commande,
                nom_stockage=nom,
                cle_enveloppee=chiffre.cle_enveloppee,
                cle_version=chiffre.cle_version,
                empreinte_sha256=chiffrement.empreinte_sha256(contenu),
                taille_octets=len(contenu),
                depose_par=acteur,
            )
            rapport.save(force_insert=True)
            commande.marquer_livree(acteur=acteur, request=request)
    except (DepotImpossible, IntegrityError, ValidationError, PermissionDenied):
        _supprimer(store, ecrit)
        log_action(
            request=request,
            action=ActionType.RAPPORT_DEPOSE,
            actor=acteur,
            target_type="commande",
            target_id=str(commande_id),
            result=Result.ECHEC,
        )
        raise
    except Exception:
        _supprimer(store, ecrit)
        raise

    log_action(
        request=request,
        action=ActionType.RAPPORT_DEPOSE,
        actor=acteur,
        target_type="rapport",
        target_id=str(rapport.pk),
        result=Result.SUCCES,
        detail=f"commande:{commande.pk} sha256:{rapport.empreinte_sha256[:16]}",
    )
    return rapport


def _supprimer(store, nom):
    if nom:
        try:
            store.delete(nom)
        except OSError:
            logger.exception("Fichier de rapport orphelin non supprimé.")


def lire_rapport(rapport: Rapport) -> bytes:
    try:
        with stockage().open(rapport.nom_stockage, "rb") as f:
            donnees = f.read()
        clair = chiffrement.dechiffrer(
            chiffrement.ContenuChiffre(
                donnees=donnees,
                cle_enveloppee=bytes(rapport.cle_enveloppee),
                cle_version=rapport.cle_version,
            ),
            str(rapport.pk),
        )
    except (OSError, chiffrement.ErreurChiffrement) as exc:
        raise RapportCorrompu() from exc
    if chiffrement.empreinte_sha256(clair) != rapport.empreinte_sha256:
        raise RapportCorrompu()
    return clair


# ── Rotation de la clé maître (docs/securite/ROTATION_SECRETS.md) ─────────────


@dataclass
class BilanRotation:
    a_traiter: int = 0
    reenveloppes: int = 0
    echecs: list[str] = field(default_factory=list)


def reenvelopper_rapports(
    *, simulation: bool = False, verifier: bool = True
) -> BilanRotation:
    """Ré-enveloppe la DEK de chaque rapport qui n'utilise pas la clé active.

    Pour chaque rapport, dans sa propre transaction et sous verrou :
    1. (verifier) le fichier est relu, déchiffré et son empreinte SHA-256
       contrôlée avec l'ancienne clé : on ne touche jamais un rapport déjà
       illisible ;
    2. la DEK est ré-enveloppée avec la clé active ;
    3. (verifier) le rapport est relu avec la nouvelle enveloppe ; en cas
       d'échec, la transaction est annulée et l'ancienne enveloppe conservée.
    Échoue fermé si la configuration des clés est invalide (ImproperlyConfigured).
    """
    _, active = chiffrement.charger_cles()
    bilan = BilanRotation()
    ids = list(Rapport.objects.exclude(cle_version=active).values_list("pk", flat=True))
    bilan.a_traiter = len(ids)
    for pk in ids:
        try:
            with transaction.atomic():
                rapport = Rapport.objects.select_for_update().get(pk=pk)
                if rapport.cle_version == active:
                    continue  # traité entre-temps par une autre exécution
                if verifier:
                    lire_rapport(rapport)
                enveloppe, version = chiffrement.reenvelopper(
                    bytes(rapport.cle_enveloppee), rapport.cle_version, str(pk)
                )
                if simulation:
                    bilan.reenveloppes += 1
                    continue
                # save() refuse toute modification d'un rapport : seule
                # l'enveloppe de la clé change ici, par une mise à jour
                # conditionnelle (le fichier et l'empreinte restent identiques).
                Rapport.objects.filter(pk=pk, cle_version=rapport.cle_version).update(
                    cle_enveloppee=enveloppe, cle_version=version
                )
                if verifier:
                    lire_rapport(Rapport.objects.get(pk=pk))
                bilan.reenveloppes += 1
        except (RapportCorrompu, chiffrement.ErreurChiffrement):
            # Aucune donnée sensible dans le journal : seulement l'identifiant.
            logger.error("Rotation impossible pour le rapport %s.", pk)
            bilan.echecs.append(str(pk))
    logger.info(
        "Rotation des clés de rapports : %s à traiter, %s ré-enveloppé(s), "
        "%s échec(s)%s.",
        bilan.a_traiter,
        bilan.reenveloppes,
        len(bilan.echecs),
        " (simulation)" if simulation else "",
    )
    return bilan
