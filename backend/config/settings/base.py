"""
Paramètres Django communs à tous les environnements.
SECRET_KEY et les credentials DB sont lus depuis l'environnement ;
une erreur explicite est levée en prod si SECRET_KEY est absente.
"""
import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# --- Sécurité ----------------------------------------------------------------
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")

DEBUG = False

ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("ALLOWED_HOSTS", "").split(",")
    if h.strip()
]

# --- Applications ------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.staticfiles",
    "django_prometheus",
    "rest_framework",
    "drf_spectacular",
    "rest_framework_simplejwt.token_blacklist",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "apps.accounts",
    "apps.auth",
    "apps.audit",
    "apps.health",
    "apps.payments",
    "apps.catalogue",
    "apps.missions",
    "apps.rapports",
    "apps.chatbot",
]

# --- Utilisateurs ------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"

# --- Hachage des mots de passe (Argon2 — ENF-S01) ----------------------------
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",  # fallback migration
]

# Règles des nouveaux mots de passe (docs/iam.md, ASVS 5.0 V6.2).
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "apps.auth.validateurs.LongueurMaximale"},
    {"NAME": "apps.auth.validateurs.MotDePasseCourant"},
    {"NAME": "apps.auth.validateurs.MotsDuContexte"},
    {
        "NAME": "django.contrib.auth.password_validation."
        "UserAttributeSimilarityValidator",
        "OPTIONS": {"user_attributes": ("email",)},
    },
]

# Clés de chiffrement des secrets TOTP, « nouvelle,ancienne ». Vide : clé
# dérivée de SECRET_KEY (docs/securite/ROTATION_SECRETS.md).
TOTP_CLES = os.environ.get("TOTP_CLES", "")
# Nom affiché dans l'application d'authentification. À différencier par
# environnement : sinon le même compte en local et sur le staging donne deux
# entrées identiques, et un code de l'une est refusé par l'autre.
OTP_TOTP_ISSUER = os.environ.get("TOTP_EMETTEUR") or "SecOnDemand"

# --- Django REST Framework ---------------------------------------------------
# Nombre de reverse proxies de confiance devant Django (nginx = 1).
# Sans ce réglage, DRF prend l'en-tête X-Forwarded-For entier comme identité
# du client : un attaquant qui le change à chaque requête contourne la
# limitation par IP (T01). Avec 1, seule l'adresse ajoutée par notre nginx
# (la dernière de la liste) est retenue.
NUM_PROXIES = int(os.environ.get("NUM_PROXIES", "1"))

REST_FRAMEWORK = {
    "NUM_PROXIES": NUM_PROXIES,
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.auth.authentification.JWTSessionAuthentication",
    ],
    # Refus par défaut : toute vue doit explicitement autoriser l'accès (ENF-S03)
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "100/day",
        "user": "1000/day",
        # login est géré par LoginRateThrottle.parse_rate (fenêtre 15 min)
        "chat": "20/hour",
    },
    "EXCEPTION_HANDLER": "apps.auth.exceptions.secure_exception_handler",
    # Requis par drf-spectacular : sans lui /api/schema/ lève une erreur
    # et Schemathesis (DAST d'API) ne peut rien tester.
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}

# --- SimpleJWT (ENF-S01) ------------------------------------------------------
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,       # rotation à chaque refresh
    "BLACKLIST_AFTER_ROTATION": True,    # l'ancien refresh token est révoqué
    "UPDATE_LAST_LOGIN": True,
    # Changer le mot de passe invalide tous les jetons déjà émis.
    "CHECK_REVOKE_TOKEN": True,
    "TOKEN_REFRESH_SERIALIZER": (
        "apps.auth.authentification.RefreshSessionSerializer"
    ),
    "ALGORITHM": "HS256",
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
    "TOKEN_OBTAIN_SERIALIZER": "apps.auth.serializers.LoginSerializer",
}

# --- Cache (nécessaire pour le rate-limiting de connexion) -------------------
# Cache partagé par tous les workers gunicorn (table PostgreSQL créée par la
# migration audit 0002). Un cache en mémoire (LocMemCache) est propre à chaque
# processus : avec 2 workers, le compteur du verrouillage par compte et celui
# du throttle par IP étaient répartis entre les processus et l'attaquant
# obtenait plus d'essais que la limite (ENF-S02, T01).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "secondemand_cache",
    }
}

# --- Middleware ---------------------------------------------------------------
MIDDLEWARE = [
    "django_prometheus.middleware.PrometheusBeforeMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django_prometheus.middleware.PrometheusAfterMiddleware",
]

ROOT_URLCONF = "config.urls"

WSGI_APPLICATION = "config.wsgi.application"

# --- Templates ---------------------------------------------------------------
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,  # cherche templates/ dans chaque app installée
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
            ],
        },
    },
]

# --- Base de données ---------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "secondemand"),
        "USER": os.environ.get("POSTGRES_USER", "secondemand_user"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ.get("POSTGRES_HOST", "db"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }
}

# --- Internationalisation -----------------------------------------------------
LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# --- Fichiers statiques ------------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Paiements (orchestrateur Hyperswitch, TP2) -----------------------------
# Adresse de l'API vue depuis le conteneur backend (réseau Docker
# hyperswitch_router_net), et non localhost:8080 qui est l'adresse du navigateur.
HYPERSWITCH_BASE_URL = os.environ.get(
    "HYPERSWITCH_BASE_URL", "http://hyperswitch-server:8080"
)
# Clé API secrète (Control Center → Developers → API Keys) : serveur seulement.
HYPERSWITCH_API_KEY = os.environ.get("HYPERSWITCH_API_KEY", "")
# Profil (pro_…) auquel les paiements sont rattachés.
HYPERSWITCH_PROFILE_ID = os.environ.get("HYPERSWITCH_PROFILE_ID", "")
# Payment Response Hash Key : signe les webhooks en HMAC-SHA512.
# Vide = tous les webhooks sont refusés (fail closed).
HYPERSWITCH_WEBHOOK_KEY = os.environ.get("HYPERSWITCH_WEBHOOK_KEY", "")
HYPERSWITCH_TIMEOUT_SECONDES = float(
    os.environ.get("HYPERSWITCH_TIMEOUT_SECONDES", "10")
)

# --- Rapports de mission (EF-10, EF-11, ENF-S08) ----------------------------
# Clés maîtres AES-256 : jamais dans le dépôt, injectées par l'environnement
# (coffre de secrets en production). Format : "v1:<base64url>,v2:<...>".
RAPPORTS_CLES = os.environ.get("RAPPORTS_CLES", "")
RAPPORTS_CLE_ACTIVE = os.environ.get("RAPPORTS_CLE_ACTIVE", "")
# Répertoire hors des fichiers statiques : jamais servi par nginx.
RAPPORTS_STOCKAGE_DIR = os.environ.get(
    "RAPPORTS_STOCKAGE_DIR", str(BASE_DIR / "stockage_rapports")
)
RAPPORT_TAILLE_MAX = 10 * 1024 * 1024  # 10 Mio
RAPPORT_LIEN_DUREE_SECONDES = 300  # lien de téléchargement : 5 minutes

# --- E-mails de compte (EF-05, EF-06) ----------------------------------------
# Même serveur que les alertes Grafana, « hôte:port ». STARTTLS exigé, certificat
# vérifié. Sans serveur, rien n'est envoyé (dev.py affiche dans les logs) : le
# lien de réinitialisation ne doit jamais finir dans les journaux de production.
EMAIL_ACTIF = os.environ.get("ALERTES_SMTP_ACTIF", "").lower() == "true"
EMAIL_BACKEND = (
    "django.core.mail.backends.smtp.EmailBackend"
    if EMAIL_ACTIF
    else "django.core.mail.backends.dummy.EmailBackend"
)
EMAIL_HOST, _, _port_smtp = os.environ.get("ALERTES_SMTP_HOTE", "").partition(":")
EMAIL_PORT = int(_port_smtp or 587)
EMAIL_HOST_USER = os.environ.get("ALERTES_SMTP_UTILISATEUR", "")
EMAIL_HOST_PASSWORD = os.environ.get("ALERTES_SMTP_MOT_DE_PASSE", "")
EMAIL_USE_TLS = True
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = (
    os.environ.get("ALERTES_SMTP_EXPEDITEUR") or "noreply@secondemand.invalid"
)
# Adresse du site, mise dans les liens des e-mails (jamais déduite de l'en-tête
# Host, qu'un attaquant peut choisir).
FRONTEND_URL = (os.environ.get("FRONTEND_URL") or "http://localhost:8080").rstrip("/")

# --- Chatbot (Groq) ----------------------------------------------------------
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")

# --- Documentation OpenAPI (drf-spectacular) ---------------------------------
SPECTACULAR_SETTINGS = {
    "TITLE": "SecOnDemand API",
    "DESCRIPTION": "Plateforme de services de cybersécurité à la demande",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": "/api/",
}

# --- Journaux applicatifs (ENF-S13) ------------------------------------------
# Sortie JSON sur stdout (collectée par Docker), données sensibles masquées.
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "donnees_sensibles": {
            "()": "apps.audit.journalisation.FiltreDonneesSensibles",
        },
    },
    "formatters": {
        "json": {"()": "apps.audit.journalisation.JsonFormatter"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["donnees_sensibles"],
        },
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
        # Les requêtes SQL ne sont jamais journalisées (paramètres sensibles).
        "django.db.backends": {"level": "WARNING", "propagate": True},
    },
}
