# ── Étape 1 : build ─────────────────────────────────────────────────────────
FROM node:24-alpine AS builder

WORKDIR /app

# Copier les manifestes de dépendances en premier (cache Docker).
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts

# Copier le reste du code et construire.
COPY . .
RUN npm run build

# ── Étape 2 : image de production (nginx non root) ───────────────────────────
# nginx:1.27-alpine inclut un utilisateur "nginx" (UID 101) précréé.
# On reconfigure nginx pour écouter sur le port 8080 (> 1024) afin de
# pouvoir lancer le processus sans privilèges root.
FROM nginx:1.31-alpine AS production

# Correctif PR #39 (Trivy image web, commit 366c223) : 3 CRITIQUE
# dans l'image Alpine 3.21.3 — CVE-2026-111497 brotli-libs 1.1.0-r2
# (corrigée en 1.1.1-r0) et CVE-2026-31789 libcrypto3 / libssl3
# 3.3.3-r0 (corrigées en 3.3.7-r0). On met à jour les paquets
# système de l'image finale, sans changer la version de nginx.
RUN apk update && apk upgrade --no-cache

# Supprimer la configuration nginx par défaut.
RUN rm /etc/nginx/conf.d/default.conf

# Configuration nginx adaptée : port 8080, non root, logs vers stdout/stderr.
COPY nginx.conf /etc/nginx/conf.d/app.conf

# Copier les fichiers statiques buildés.
COPY --from=builder /app/dist /usr/share/nginx/html

# Ajuster les droits pour l'utilisateur nginx (UID 101).
RUN chown -R nginx:nginx /usr/share/nginx/html \
    && chown -R nginx:nginx /var/cache/nginx \
    && chown -R nginx:nginx /var/log/nginx \
    && touch /var/run/nginx.pid \
    && chown nginx:nginx /var/run/nginx.pid

USER nginx

EXPOSE 8080

# Santé de l'application (Checkov CKV_DOCKER_2) : la page d'accueil
# doit répondre. wget est fourni par BusyBox dans l'image Alpine.
# Correctif test local 6 déc. : dans ce conteneur, nginx écoute
# sur le port 80, pas 8080 (8080, c'est seulement le port vu de
# l'extérieur, par le nginx frontal). Avec 8080, le conteneur
# restait "unhealthy" dans docker ps, alors que le site marchait.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -q -O /dev/null http://localhost:80/ || exit 1

CMD ["nginx", "-g", "daemon off;"]
