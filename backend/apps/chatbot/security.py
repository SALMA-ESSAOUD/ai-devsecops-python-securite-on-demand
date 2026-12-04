import re

PATTERNS = [
    r"ignore (all |previous |above )?instructions?",
    r"forget (everything|all|your instructions)",
    r"you are now",
    r"act as (a|an|if)",
    r"jailbreak",
    r"DAN mode",
    r"pretend (you are|to be)",
    r"bypass (your|the|all)",
    r"disregard (your|the|all)",
    r"new instructions?:",
]

_COMPILED = [re.compile(p, re.IGNORECASE) for p in PATTERNS]


def detect_prompt_injection(text: str) -> bool:
    """Return True if any prompt-injection pattern is detected in text."""
    return any(pattern.search(text) for pattern in _COMPILED)
