#!/usr/bin/env bash
# Scans ZAP locaux de SecOnDemand (P2) : baseline sur le site, puis scan d'API
# actif et authentifié à partir du schéma OpenAPI (/api/schema/).
#
# Même image et mêmes règles (.github/zap/rules.tsv) que dast.yml, mais contre la
# stack locale (APP_PORT=8088, Hyperswitch sur 8080). À lancer depuis la racine
# du dépôt, stack démarrée :
#   bash docs/securite/zap-local/zap_local.sh [DOSSIER_RAPPORTS]
#
# - ZAP tourne dans Docker et joint l'application par host.docker.internal ;
#   l'en-tête Host est réécrit en localhost:8088 (ALLOWED_HOSTS de Django).
# - Le jeton JWT d'un client neuf (zap-xxxxxx@test.local, sans mot de passe)
#   est créé dans le conteneur backend et passé à ZAP par variable
#   d'environnement : il n'est ni affiché ni écrit dans les rapports.
# - Le scan actif envoie des milliers de requêtes (inscriptions, commandes…) :
#   seulement sur la stack locale, jamais sur le staging sans prévenir P4.
set -euo pipefail

SORTIE="${1:-$(pwd)/zap-rapports}"
CIBLE="http://host.docker.internal:${APP_PORT:-8088}"
HOTE="localhost:${APP_PORT:-8088}"
IMAGE="ghcr.io/zaproxy/zaproxy:stable"
mkdir -p "$SORTIE"
cp .github/zap/rules.tsv "$SORTIE/"

HOST_REWRITE="-config replacer.full_list(0).description=host \
-config replacer.full_list(0).enabled=true \
-config replacer.full_list(0).matchtype=REQ_HEADER \
-config replacer.full_list(0).matchstr=Host \
-config replacer.full_list(0).replacement=$HOTE"

echo "== Baseline (passif) sur $CIBLE"
MSYS_NO_PATHCONV=1 docker run --rm -v "$SORTIE:/zap/wrk:rw" "$IMAGE" \
  zap-baseline.py -t "$CIBLE" -c rules.tsv -a -j -m 3 \
  -J baseline.json -r baseline.html -w baseline.md -z "$HOST_REWRITE" || true

echo "== Jeton d'un client de test neuf"
ZAP_AUTH_HEADER_VALUE="Bearer $(docker compose exec -T backend python manage.py shell -c "
import uuid
from rest_framework_simplejwt.tokens import RefreshToken
from apps.accounts.models import User
u = User.objects.create_user(email=f'zap-{uuid.uuid4().hex[:6]}@test.local', password=None)
print('T=' + str(RefreshToken.for_user(u).access_token))" | sed -n 's/^T=//p')"
export ZAP_AUTH_HEADER_VALUE

echo "== Scan d'API actif et authentifié (OpenAPI, 15 min max)"
MSYS_NO_PATHCONV=1 docker run --rm -e ZAP_AUTH_HEADER_VALUE -v "$SORTIE:/zap/wrk:rw" "$IMAGE" \
  zap-api-scan.py -t "$CIBLE/api/schema/" -f openapi -O "$CIBLE" -c rules.tsv -a \
  -J api.json -r api.html -w api.md \
  -z "-config scanner.maxScanDurationInMins=15 $HOST_REWRITE" || true

echo "Rapports : $SORTIE"
