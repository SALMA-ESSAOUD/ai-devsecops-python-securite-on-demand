"""Compteur Prometheus des paiements refusés par l'anti-fraude (Grafana)."""
from prometheus_client import Counter

paiement_antifraude_total = Counter(
    "secondemand_paiement_antifraude_total",
    "Créations de paiement refusées par l'anti-fraude",
    ["raison"],  # trop_de_tentatives, trop_d_echecs
)
