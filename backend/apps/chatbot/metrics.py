"""Compteur Prometheus des messages refusés par le chatbot (visible dans Grafana)."""

from prometheus_client import Counter

chatbot_refus_total = Counter(
    "secondemand_chatbot_refus_total",
    "Messages refusés par le chatbot",
    ["raison"],  # injection, canari, prompt_systeme, lien_externe, secret, blocage…
)
