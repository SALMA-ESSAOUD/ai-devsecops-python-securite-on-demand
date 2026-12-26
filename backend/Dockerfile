# ── Étape unique : image de production ──────────────────────────────────────
FROM python:3.14-slim

# Variables Python : pas de .pyc sur disque, logs non bufférisés (utile pour
# Docker), et PYTHONPATH pointe sur le répertoire de travail.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

# Installer les dépendances système minimales, puis nettoyer le cache apt
# dans la même couche pour réduire la taille de l'image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Copier uniquement requirements.txt en premier pour profiter du cache Docker :
# la couche pip ne se reconstruit que si requirements.txt change.
COPY requirements.txt .
RUN rm -f /usr/local/lib/python3.14/ensurepip/_bundled/setuptools-*.whl
RUN pip install --no-cache-dir --upgrade "setuptools>=78.1.1" && pip install --no-cache-dir -r requirements.txt

# Copier le code applicatif.
COPY . .

# Créer un utilisateur non root dédié (UID 1001) et lui donner la propriété
# du répertoire de travail. Exécuter en non-root réduit la surface d'attaque
# en cas de faille applicative (pas de privilège pour écrire hors /app).
#
# Le dossier des rapports est créé ici avec le bon propriétaire : Docker recopie
# ces droits dans un volume neuf. Sinon le volume appartient à root et le dépôt
# d'un rapport échoue (PermissionError, erreur 500).
RUN adduser --system --no-create-home --uid 1001 appuser \
    && mkdir -p -m 700 /app/stockage_rapports \
    && chown -R appuser /app
USER appuser

EXPOSE 8000

# Santé de l'application (Checkov CKV_DOCKER_2, supervision T1-05) :
# l'endpoint /api/health/ renvoie {"status": "ok"}.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health/')" || exit 1

# Script de démarrage : applique les migrations puis lance gunicorn.
CMD ["sh", "-c", "python manage.py migrate --noinput && gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --timeout 30 --access-logfile - --error-logfile -"]
