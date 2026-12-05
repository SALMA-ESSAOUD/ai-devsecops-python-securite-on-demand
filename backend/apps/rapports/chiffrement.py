"""
Chiffrement des rapports au repos (ENF-S08, A04 Cryptographic Failures).

Schéma « enveloppe » :
- chaque rapport est chiffré avec une clé de données (DEK) aléatoire de
  256 bits, propre à ce fichier, en AES-256-GCM (chiffrement authentifié :
  toute altération du fichier est détectée au déchiffrement) ;
- la DEK est elle-même chiffrée (« enveloppée ») par la clé maître active
  (KEK), puis stockée en base avec le numéro de version de la KEK ;
- l'identifiant du rapport est lié comme donnée associée (AAD) : un fichier
  chiffré ne peut pas être échangé avec celui d'un autre rapport ;
- nonces aléatoires de 96 bits, jamais réutilisés (une DEK = un fichier).

Configuration (variables d'environnement, jamais dans le dépôt, ENF-S09) :
  RAPPORTS_CLES        "v1:<base64url 32 octets>,v2:<...>"
  RAPPORTS_CLE_ACTIVE  "v2"

Rotation : ajouter une nouvelle version et la rendre active. Les nouveaux
rapports utilisent la nouvelle clé ; les anciens restent lisibles tant que
leur version est conservée dans RAPPORTS_CLES. La commande
`python manage.py rotation_cles_rapports` ré-enveloppe leur DEK avec la clé
active (le fichier n'est pas réécrit), après quoi l'ancienne version peut
être retirée. Procédure : docs/securite/ROTATION_SECRETS.md.

Générer une clé :
  python -c "import os,base64;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
"""

import base64
import binascii
import hashlib
import os
import re
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

TAILLE_CLE = 32  # AES-256
TAILLE_NONCE = 12  # 96 bits, recommandé pour GCM
_VERSION_RE = re.compile(r"\A[a-z0-9]{1,16}\Z")


class ErreurChiffrement(Exception):
    """Déchiffrement impossible : clé absente, données altérées ou échangées."""


@dataclass(frozen=True)
class ContenuChiffre:
    donnees: bytes  # nonce || texte chiffré || tag
    cle_enveloppee: bytes  # nonce || DEK chiffrée || tag
    cle_version: str


def _decoder_cle(version: str, valeur: str) -> bytes:
    try:
        valeur = valeur.strip()
        # validate=True : tout caractère hors alphabet base64url est une
        # erreur (par défaut, Python les ignorerait silencieusement).
        cle = base64.b64decode(
            valeur + "=" * (-len(valeur) % 4), altchars=b"-_", validate=True
        )
    except (ValueError, binascii.Error) as exc:
        raise ImproperlyConfigured(
            f"Clé de rapports {version} : base64 invalide."
        ) from exc
    if len(cle) != TAILLE_CLE:
        raise ImproperlyConfigured(
            f"Clé de rapports {version} : {TAILLE_CLE} octets attendus."
        )
    return cle


def charger_cles() -> tuple[dict[str, bytes], str]:
    """Lit et valide les clés maîtres. Échoue fermé si la configuration
    est absente ou invalide : aucun rapport n'est jamais stocké en clair."""
    brut = getattr(settings, "RAPPORTS_CLES", "") or ""
    active = (getattr(settings, "RAPPORTS_CLE_ACTIVE", "") or "").strip()
    cles: dict[str, bytes] = {}
    for element in filter(None, (e.strip() for e in brut.split(","))):
        version, sep, valeur = element.partition(":")
        version = version.strip()
        if not sep or not _VERSION_RE.match(version):
            raise ImproperlyConfigured(
                "RAPPORTS_CLES : format « version:clé » attendu."
            )
        if version in cles:
            raise ImproperlyConfigured(f"RAPPORTS_CLES : version {version} en double.")
        cles[version] = _decoder_cle(version, valeur)
    if not cles:
        raise ImproperlyConfigured("RAPPORTS_CLES n'est pas configurée.")
    if active not in cles:
        raise ImproperlyConfigured("RAPPORTS_CLE_ACTIVE ne désigne aucune clé connue.")
    return cles, active


def _aad(rapport_id: str, usage: str) -> bytes:
    return f"secondemand:rapport:{usage}:{rapport_id}".encode()


def _chiffrer(cle: bytes, clair: bytes, aad: bytes) -> bytes:
    nonce = os.urandom(TAILLE_NONCE)
    return nonce + AESGCM(cle).encrypt(nonce, clair, aad)


def _dechiffrer(cle: bytes, blob: bytes, aad: bytes) -> bytes:
    if len(blob) < TAILLE_NONCE + 16:
        raise ErreurChiffrement("Données chiffrées tronquées.")
    try:
        return AESGCM(cle).decrypt(blob[:TAILLE_NONCE], blob[TAILLE_NONCE:], aad)
    except InvalidTag as exc:
        raise ErreurChiffrement("Authentification du contenu échouée.") from exc


def chiffrer(clair: bytes, rapport_id: str) -> ContenuChiffre:
    cles, active = charger_cles()
    dek = AESGCM.generate_key(bit_length=256)
    return ContenuChiffre(
        donnees=_chiffrer(dek, clair, _aad(rapport_id, "contenu")),
        cle_enveloppee=_chiffrer(cles[active], dek, _aad(rapport_id, "dek")),
        cle_version=active,
    )


def dechiffrer(contenu: ContenuChiffre, rapport_id: str) -> bytes:
    cles, _ = charger_cles()
    kek = cles.get(contenu.cle_version)
    if kek is None:
        raise ErreurChiffrement("Version de clé inconnue.")
    dek = _dechiffrer(kek, contenu.cle_enveloppee, _aad(rapport_id, "dek"))
    return _dechiffrer(dek, contenu.donnees, _aad(rapport_id, "contenu"))


def reenvelopper(
    cle_enveloppee: bytes, cle_version: str, rapport_id: str
) -> tuple[bytes, str]:
    """Rotation de la clé maître : déchiffre la DEK avec l'ancienne KEK et la
    ré-enveloppe avec la KEK active. Le fichier chiffré n'est pas touché (même
    DEK) ; une fois tous les rapports traités, l'ancienne KEK peut être retirée
    de RAPPORTS_CLES. Renvoie (nouvelle enveloppe, version active)."""
    cles, active = charger_cles()
    ancienne = cles.get(cle_version)
    if ancienne is None:
        raise ErreurChiffrement("Version de clé inconnue.")
    aad = _aad(rapport_id, "dek")
    dek = _dechiffrer(ancienne, cle_enveloppee, aad)
    return _chiffrer(cles[active], dek, aad), active


def empreinte_sha256(donnees: bytes) -> str:
    return hashlib.sha256(donnees).hexdigest()
