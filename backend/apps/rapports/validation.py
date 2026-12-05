"""
Validation des rapports déposés (EF-10, A05, A08).

Le type déclaré par le navigateur (Content-Type) et le nom du fichier sont
contrôlés par l'expéditeur : ils ne font jamais foi. On vérifie le contenu.

Contrôles :
- taille entre 1 octet et RAPPORT_TAILLE_MAX ;
- extension .pdf (cohérence) ;
- signature réelle d'un PDF (« %PDF-1.x » ou « %PDF-2.0 » en tête) et
  marqueur de fin « %%EOF » ;
- refus des PDF chiffrés (contenu non inspectable) et des PDF à contenu
  actif (JavaScript, lancement de programme, fichiers embarqués, actions
  automatiques, formulaires XFA...). Les noms PDF obfusqués par
  échappement « #xx » sont décodés avant la recherche.

Limite connue : des mots-clés placés dans un flux compressé (object
stream) échappent à cette recherche. Ce contrôle est une défense en
profondeur ; le fichier est de toute façon servi en pièce jointe, avec
« X-Content-Type-Options: nosniff » et une CSP « sandbox ».
"""

import re

from django.conf import settings
from django.core.exceptions import ValidationError

_SIGNATURE_RE = re.compile(rb"\A%PDF-(1\.[0-7]|2\.0)")
_ECHAPPEMENT_NOM_RE = re.compile(rb"#([0-9A-Fa-f]{2})")
_CONTENU_ACTIF_RE = re.compile(
    rb"/(JavaScript|JS|Launch|EmbeddedFile|RichMedia|XFA|OpenAction|AA"
    rb"|SubmitForm|ImportData|GoToE|GoToR|Encrypt)(?![A-Za-z0-9])"
)


def _decoder_noms(donnees: bytes) -> bytes:
    return _ECHAPPEMENT_NOM_RE.sub(lambda m: bytes([int(m.group(1), 16)]), donnees)


def valider_pdf(fichier) -> bytes:
    """Lit le fichier téléversé, le valide et renvoie son contenu."""
    taille_max = settings.RAPPORT_TAILLE_MAX
    taille = getattr(fichier, "size", None)
    if taille is None or taille <= 0:
        raise ValidationError("Fichier vide.", code="fichier_vide")
    if taille > taille_max:
        raise ValidationError("Fichier trop volumineux.", code="fichier_trop_gros")

    nom = str(getattr(fichier, "name", "") or "")
    if not nom.lower().endswith(".pdf"):
        raise ValidationError("Seuls les fichiers PDF sont acceptés.", code="extension")

    # Lecture bornée : on ne fait pas confiance à « size » seul.
    donnees = fichier.read(taille_max + 1)
    if not donnees:
        raise ValidationError("Fichier vide.", code="fichier_vide")
    if len(donnees) > taille_max:
        raise ValidationError("Fichier trop volumineux.", code="fichier_trop_gros")

    if not _SIGNATURE_RE.match(donnees):
        raise ValidationError("Le fichier n'est pas un PDF valide.", code="signature")
    if b"%%EOF" not in donnees[-2048:]:
        raise ValidationError("PDF incomplet.", code="pdf_incomplet")

    trouve = _CONTENU_ACTIF_RE.search(_decoder_noms(donnees))
    if trouve:
        raise ValidationError(
            "PDF refusé : contenu actif ou chiffré non autorisé.",
            code="contenu_actif",
        )
    return donnees
