"""
Compteurs Prometheus personnalisés pour la plateforme SecOnDemand.

Ces métriques complètent celles générées automatiquement par django-prometheus
(requêtes HTTP, temps de réponse, erreurs DB, etc.).

Les compteurs sont incrémentés depuis log_action() et les vues auth.
"""
from prometheus_client import Counter

# Connexions réussies / échouées (ENF-S02 — détection de force brute)
auth_login_total = Counter(
    "secondemand_auth_login_total",
    "Nombre total de tentatives de connexion",
    # "bloque" : limite par adresse IP ; "verrouille" : compte bloqué
    ["result"],  # "succes", "echec", "verrouille", "bloque"
)

# Inscriptions
auth_register_total = Counter(
    "secondemand_auth_register_total",
    "Nombre total d'inscriptions",
    ["result"],
)

# Paiements (sera incrémenté par la Personne 2)
payment_total = Counter(
    "secondemand_payment_total",
    "Nombre total de paiements",
    ["result"],  # "confirme", "echec"
)

# Téléchargements de rapports
report_download_total = Counter(
    "secondemand_report_download_total",
    "Nombre total de téléchargements de rapports",
)

# Chaque série existe dès le démarrage, à 0. Sans cela, une série qui apparaît
# directement à 1 (premier verrouillage, premier paiement refusé) a un
# increase() nul pour Prometheus et l'alerte correspondante ne se déclenche pas.
for _resultat in ("succes", "echec", "verrouille", "bloque"):
    auth_login_total.labels(result=_resultat)
for _resultat in ("succes", "echec"):
    auth_register_total.labels(result=_resultat)
for _resultat in ("confirme", "echec"):
    payment_total.labels(result=_resultat)
