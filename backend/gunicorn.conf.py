"""
Configuration gunicorn chargée automatiquement (fichier ./gunicorn.conf.py).

Métriques Prometheus en mode multiprocessus (supervision T1-05) : sans cela,
chaque worker garde ses propres compteurs en mémoire et /metrics renvoie les
valeurs du seul worker qui répond. Prometheus voit alors des compteurs qui
« repartent à zéro » à chaque collecte et les alertes fondées sur increase()
(compte verrouillé, anomalie de paiement) ne se déclenchent pas.

Les options de la ligne de commande (--workers, --bind...) restent prioritaires.
"""
import os
import shutil

REPERTOIRE_METRIQUES = os.environ.setdefault(
    "PROMETHEUS_MULTIPROC_DIR", "/tmp/prometheus_multiproc"
)


def on_starting(server):
    # Processus maître, avant le lancement des workers : on repart d'un
    # répertoire vide pour ne pas additionner les valeurs d'un ancien démarrage.
    shutil.rmtree(REPERTOIRE_METRIQUES, ignore_errors=True)
    os.makedirs(REPERTOIRE_METRIQUES, exist_ok=True)


def child_exit(server, worker):
    from prometheus_client import multiprocess

    multiprocess.mark_process_dead(worker.pid)
