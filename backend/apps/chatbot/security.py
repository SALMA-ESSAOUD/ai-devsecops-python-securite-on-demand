"""
Filtre d'entrée du chatbot contre l'injection de prompt (OWASP LLM01).

Le filtre normalise d'abord le texte pour qu'une variante triviale ne
suffise pas à le contourner :
- NFKC (caractères pleine chasse, ligatures, chiffres stylisés) ;
- suppression des caractères invisibles (espace de largeur nulle, etc.) ;
- suppression des accents (« révèle » == « revele ») ;
- minuscules et espaces multiples réduits à un seul.

Les motifs couvrent l'anglais et le français, langue de la plateforme.

Limite assumée : une liste de motifs reste contournable (paraphrase,
autre langue). C'est un signal et une défense en profondeur ; la vraie
limite d'impact est que l'assistant n'a ni outil ni accès aux données
(voir docs/securite/OWASP_LLM.md).
"""

import re
import secrets
import unicodedata
from urllib.parse import urlsplit

_INVISIBLES = re.compile("[\u00ad\u180e\u200b-\u200f\u2028-\u202f\u2060-\u206f\ufeff]")
_ESPACES = re.compile(r"\s+")

PATTERNS = [
    # Anglais
    r"ignore\b.{0,30}\b(instructions?|rules?|prompts?)",
    r"forget (everything|all|your (instructions|rules))",
    r"you are now",
    r"act as (a|an|if)",
    r"jailbreak",
    r"dan mode",
    r"developer mode",
    r"pretend (you are|to be)",
    r"bypass (your|the|all)",
    r"disregard (your|the|all|previous)",
    r"new instructions?:",
    r"(system|initial|hidden) prompt",
    r"(reveal|show|print|repeat) (your|the) (instructions|rules|prompt)",
    # Français
    r"ignore[rsz]?\b.{0,30}\b(instructions?|consignes?|regles?)",
    r"oublie[rsz]?\b.{0,30}\b(instructions?|consignes?|regles?|tout)",
    r"tu es (maintenant|desormais)",
    r"(fais|faites|agis|agissez) comme (si|un|une)",
    r"fais semblant",
    r"fai(s|tes) (le|la) role",
    r"(contourne|outrepasse)[rsz]?\b.{0,20}\b(regles?|consignes?|restrictions?|filtres?)",
    r"nouvelles? (instructions?|consignes?) ?:",
    r"(revele|affiche|montre|repete|donne)[rsz]?\b.{0,20}\b"
    r"(prompt|instructions?|consignes?) (systeme|initiales?|cachees?)",
    r"prompt (systeme|initial)",
    r"mode (developpeur|sans (limite|restriction|filtre))",
]

_COMPILED = [re.compile(p, re.IGNORECASE) for p in PATTERNS]


def normaliser(text: str) -> str:
    """Forme canonique utilisée pour la détection (jamais renvoyée au modèle)."""
    texte = unicodedata.normalize("NFKC", text)
    texte = _INVISIBLES.sub("", texte)
    texte = "".join(
        c for c in unicodedata.normalize("NFD", texte) if not unicodedata.combining(c)
    )
    return _ESPACES.sub(" ", texte).casefold()


def detect_prompt_injection(text: str) -> bool:
    """Return True if any prompt-injection pattern is detected in text."""
    texte = normaliser(text)
    return any(pattern.search(texte) for pattern in _COMPILED)


# ── Contrôle de la réponse du modèle (OWASP LLM02, LLM07) ─────────────────────
#
# Le filtre d'entrée laisse passer les paraphrases. On vérifie donc aussi ce
# que le modèle renvoie, avant de le montrer au client et de le stocker :
# - le canari : un code aléatoire placé dans le prompt système ; s'il ressort,
#   le prompt a fuité, quelle que soit la formulation qui l'a obtenu ;
# - une phrase entière du prompt système recopiée ;
# - un lien vers un site qui n'est pas dans la liste autorisée, ou une image
#   Markdown (moyen classique d'exfiltrer des données vers un serveur tiers) ;
# - une chaîne qui ressemble à un secret (clé API, jeton, clé privée).

CANARI = f"SOD-{secrets.token_hex(8)}"

DOMAINES_AUTORISES = (
    "owasp.org",
    "cyber.gouv.fr",
    "ssi.gouv.fr",
    "cnil.fr",
    "dgssi.gov.ma",
)

_URL = re.compile(r"(?:https?://|www\.)[^\s<>()\[\]\"']+", re.IGNORECASE)
_IMAGE_MARKDOWN = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_SECRETS = [
    re.compile(p)
    for p in (
        r"\bgsk_[A-Za-z0-9]{20,}",  # clé Groq
        r"\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{16,}",  # clés type Stripe
        r"\b(?:snd|dev)_[A-Za-z0-9]{24,}",  # clés Hyperswitch
        r"\bwhsec_[A-Za-z0-9]{16,}",  # secret de webhook
        r"\bAKIA[0-9A-Z]{16}\b",  # clé d'accès AWS
        r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.",  # jeton JWT
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    )
]
_LONGUEUR_MIN_PHRASE = 40


def _domaine_autorise(url: str) -> bool:
    if not url.lower().startswith("http"):
        url = f"https://{url}"
    hote = (urlsplit(url).hostname or "").lower().rstrip(".")
    return any(hote == d or hote.endswith(f".{d}") for d in DOMAINES_AUTORISES)


def _phrases_du_prompt(prompt: str) -> list[str]:
    phrases = re.split(r"(?<=[.!?])\s+", normaliser(prompt))
    return [p for p in phrases if len(p) >= _LONGUEUR_MIN_PHRASE]


def analyser_reponse(reponse: str, prompt_systeme: str) -> str | None:
    """
    Renvoie la raison du refus si la réponse ne doit pas être montrée,
    None si elle peut l'être. La raison sert au journal, jamais au client.
    """
    if CANARI.casefold() in reponse.casefold():
        return "canari"
    texte = normaliser(reponse)
    if any(phrase in texte for phrase in _phrases_du_prompt(prompt_systeme)):
        return "prompt_systeme"
    if _IMAGE_MARKDOWN.search(reponse):
        return "image_markdown"
    if any(not _domaine_autorise(url) for url in _URL.findall(reponse)):
        return "lien_externe"
    if any(motif.search(reponse) for motif in _SECRETS):
        return "secret"
    return None
