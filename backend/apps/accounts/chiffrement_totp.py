"""
Chiffrement des secrets TOTP en base (AES-256-GCM, ASVS 4.0.2 2.8.2).

Une copie de la base seule ne permet plus de fabriquer des codes. La clé vient
de l'environnement : ``TOTP_CLES`` (« nouvelle,ancienne ») ou, à défaut, une clé
dérivée de ``SECRET_KEY``. Le secret est lié à son utilisateur (données
associées) : le recopier sur un autre compte le rend illisible.

Format : ``c1:<base64url(nonce 12 | secret | tag 16)>``, soit 67 caractères
pour un secret de 20 octets (la colonne de django-otp en accepte 80).
"""
import base64
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings

PREFIXE = "c1:"


class SecretIllisible(Exception):
    """Aucune clé configurée ne déchiffre ce secret."""


def _cles() -> list[AESGCM]:
    sources = [c.strip() for c in settings.TOTP_CLES.split(",") if c.strip()]
    sources.append(settings.SECRET_KEY)
    return [
        AESGCM(
            HKDF(
                algorithm=SHA256(), length=32, salt=None, info=b"secondemand.totp.c1"
            ).derive(source.encode())
        )
        for source in sources
    ]


def est_chiffre(valeur: str) -> bool:
    return valeur.startswith(PREFIXE)


def chiffrer(secret: bytes, user_id) -> str:
    nonce = os.urandom(12)
    chiffre = _cles()[0].encrypt(nonce, secret, str(user_id).encode())
    return PREFIXE + base64.urlsafe_b64encode(nonce + chiffre).decode()


def dechiffrer(valeur: str, user_id) -> bytes:
    brut = base64.urlsafe_b64decode(valeur.removeprefix(PREFIXE))
    for cle in _cles():
        try:
            return cle.decrypt(brut[:12], brut[12:], str(user_id).encode())
        except InvalidTag:
            continue
    raise SecretIllisible
