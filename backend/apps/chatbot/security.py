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
import unicodedata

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
