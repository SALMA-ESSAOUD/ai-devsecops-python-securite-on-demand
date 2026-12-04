"""
Paramètres pour l'environnement de développement local.
DEBUG est activé et un fallback de SECRET_KEY est fourni pour le confort.
Ne jamais utiliser ce fichier en production.
"""
from .base import *

DEBUG = True

# Fallback local uniquement — sans valeur en prod, prod.py lève une erreur.
if not SECRET_KEY:
    SECRET_KEY = "dev-only-insecure-secret-key-do-not-use-in-production"

if not ALLOWED_HOSTS:
    ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

# Email affiché dans les logs en dev (pas d'envoi réel)
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
FRONTEND_URL = "http://localhost:8080"

# Clé de chiffrement des rapports dérivée de la SECRET_KEY de développement
# si aucune n'est fournie. Développement et tests uniquement : en
# production, RAPPORTS_CLES absente fait échouer tout dépôt (échec fermé).
if not RAPPORTS_CLES:
    import base64
    import hashlib

    _cle_dev = hashlib.sha256(f"rapports-dev:{SECRET_KEY}".encode()).digest()
    RAPPORTS_CLES = "dev:" + base64.urlsafe_b64encode(_cle_dev).decode()
    RAPPORTS_CLE_ACTIVE = "dev"
