# Paiement en ligne avec Hyperswitch — installation et vérifications

Propriétaire : P2 (Imane Arrach). Mise en œuvre du TP2 « Paiement en ligne avec la plateforme open source Hyperswitch » dans SecOnDemand.

Hyperswitch est un orchestrateur de paiement open source : il reçoit les paiements par son SDK web, les achemine vers un processeur (ici des processeurs fictifs en mode test), gère 3-D Secure et les remboursements, et notifie le marchand par webhooks signés. **Aucune carte réelle n'est débitée.**

## 1. Architecture

```mermaid
sequenceDiagram
    participant N as Navigateur
    participant B as Backend SecOnDemand
    participant S as SDK Hyperswitch (9050)
    participant H as API Hyperswitch (8080)
    N->>B: POST /api/payments/create-payment-intent/ (commande_id)
    B->>H: POST /payments (montant et devise de la commande, api-key)
    H-->>B: payment_id, client_secret
    B-->>N: client_secret
    N->>S: HyperLoader.js, champs de carte dans une iframe
    S->>H: confirmation avec les données de carte (jamais vers B)
    H-->>B: webhook payment_succeeded signé HMAC-SHA512
    B->>H: GET /payments/{id} (statut, montant, devise, commande)
    B->>B: commande payée, reçu émis, audit
```

| Élément | Adresse vue du navigateur | Adresse vue du backend |
|---|---|---|
| API Hyperswitch | `http://localhost:8080` | `http://hyperswitch-server:8080` |
| SDK web | `http://localhost:9050` | — |
| Control Center | `http://localhost:9000` | — |
| SecOnDemand | `http://localhost:8088` (`APP_PORT`) | — |
| Webhook SecOnDemand | — | `http://secondemand-backend:8000/api/payments/webhook/` |

Le backend rejoint le réseau Docker `hyperswitch_router_net` grâce à `docker-compose.hyperswitch.yml` (TP2 Q16 : deux adresses pour le même serveur selon le réseau).

## 2. Installer Hyperswitch

```bash
git clone --depth 1 --branch latest https://github.com/juspay/hyperswitch
cd hyperswitch
scripts/setup.sh          # « 1) Standard Setup », 10 à 15 minutes la première fois
curl http://localhost:8080/health    # « health is good »
```

Control Center : `http://localhost:9000`, compte `demo@hyperswitch.com` (mot de passe donné dans le TP). L'écran d'authentification à deux facteurs peut être passé avec *Skip now*.

## 3. Récupérer les clés

Dans le Control Center :

1. **Developers → API Keys** : créer une clé API et la copier (elle ne sera plus affichée), puis copier la clé publique (`pk_…`).
2. **Developers → Payment Settings** : copier le *Profile ID* (`pro_…`). Le `merchant_id` est dans le menu du compte.
3. Générer une clé de signature des webhooks d'au moins 32 caractères :
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

Les reporter dans le `.env` de SecOnDemand (jamais dans le dépôt) :

```dotenv
HYPERSWITCH_API_KEY=<clé API>
HYPERSWITCH_PROFILE_ID=<pro_…>
HYPERSWITCH_WEBHOOK_KEY=<clé de signature>
VITE_HYPERSWITCH_PUBLISHABLE_KEY=<pk_…>
APP_PORT=8088
```

## 4. Configurer le profil Hyperswitch

Dans un terminal, avec `CLE`, `MERCHANT_ID`, `PROFILE_ID` et `CLE_WEBHOOK` renseignés :

```bash
# Clé de signature des webhooks (Payment Response Hash Key)
curl -s http://localhost:8080/account/$MERCHANT_ID/business_profile/$PROFILE_ID \
  -H "api-key: $CLE" -H "Content-Type: application/json" \
  -d "{\"payment_response_hash_key\": \"$CLE_WEBHOOK\"}"

# Blocage du test de cartes (TP2 partie 8) : 3 essais par carte et par IP
curl -s http://localhost:8080/account/$MERCHANT_ID/business_profile/$PROFILE_ID \
  -H "api-key: $CLE" -H "Content-Type: application/json" \
  -d '{"card_testing_guard_config": {
        "card_ip_blocking_status": "enabled", "card_ip_blocking_threshold": 3,
        "guest_user_card_blocking_status": "disabled", "guest_user_card_blocking_threshold": 10,
        "customer_id_blocking_status": "disabled", "customer_id_blocking_threshold": 5,
        "card_testing_guard_expiry": 3600}}'
```

Hyperswitch refuse les adresses de webhook locales : comme dans le TP, l'adresse est écrite directement en base (dossier `hyperswitch`) :

```bash
docker compose exec pg psql -U db_user -d hyperswitch_db -c "UPDATE business_profile
  SET webhook_details = '{\"webhook_url\":\"http://secondemand-backend:8000/api/payments/webhook/\",
  \"payment_created_enabled\":true,\"payment_succeeded_enabled\":true,
  \"payment_failed_enabled\":true}' WHERE profile_id = '$PROFILE_ID';"
docker compose exec redis-standalone redis-cli FLUSHALL
```

> **Attention** : `FLUSHALL` vide tout le cache de Hyperswitch, y compris les paiements gardés par le connecteur de test. Le faire **avant** les premiers paiements ; après, les remboursements de ces paiements échouent (« Payment does not exist in our records », `DC_01`).

Après cette étape, le bouton *Update* de *Payment Settings* est refusé : modifier le profil par l'API (commandes ci-dessus).

## 5. Lancer SecOnDemand avec Hyperswitch

```bash
docker compose -f docker-compose.yml -f docker-compose.hyperswitch.yml up -d --build
```

Sans `docker-compose.hyperswitch.yml`, l'application démarre normalement mais sans paiement (« non configuré »).

## 6. Staging (VM)

Sur la VM, le site est sur le port 8080 et Hyperswitch tourne à côté, sur la même machine.

1. **Taille de la VM** : Hyperswitch demande 8 Go de RAM au moins. La VM `Standard_B2s` (4 Go) ne suffit pas : passer `vm_size` à `Standard_B2ms` (8 Go) ou plus dans le `.tfvars`.
2. **Ports** (`infra/terraform/main.tf`) : 9050 (SDK) et 8090 (API Hyperswitch) ouverts, 9000 (Control Center) réservé à l'IP d'administration.
3. **Installer Hyperswitch** (section 2), puis, dans le dossier `hyperswitch`, un fichier `docker-compose.override.yml` qui déplace l'API sur 8090, fige le SDK et donne aux navigateurs l'adresse publique (`<IP_VM>` = IP de la VM) :

   ```yaml
   services:
     hyperswitch-server:
       ports: !override
         - "8090:8080"
     hyperswitch-web:
       image: docker.juspay.io/juspaydotin/hyperswitch-web:v0.135.0
       pull_policy: missing
       environment:
         - ENV_BACKEND_URL=http://<IP_VM>:8090
         - ENV_SDK_URL=http://<IP_VM>:9050
   ```

   Sans `ENV_SDK_URL`, `HyperLoader.js` se charge mais ouvre l'iframe de carte sur `http://localhost:9050`, c'est-à-dire sur le poste du client : le formulaire reste vide.

   Dans `config/dashboard.toml`, remplacer `http://localhost:8080` par `http://<IP_VM>:8090` et `http://localhost:9050` par `http://<IP_VM>:9050`, pour que le Control Center fonctionne depuis un autre poste.
4. **Clés propres au staging** : créer un compte, un marchand, un connecteur et des clés dans le Control Center de la VM (section 3). Ne jamais réutiliser les clés d'un poste de développement. Les écrire directement dans le `.env` de la VM, sans les faire passer par un chat ou un e-mail.
5. **`.env` de la VM** :

   ```env
   HYPERSWITCH_BASE_URL=http://hyperswitch-server:8080
   VITE_HYPERSWITCH_SDK_URL=http://<IP_VM>:9050
   VITE_HYPERSWITCH_API_URL=http://<IP_VM>:8090
   APP_PORT=8080
   ```

   `HYPERSWITCH_BASE_URL` garde le port interne 8080 : le backend parle à Hyperswitch par le réseau Docker. La CSP de nginx reprend automatiquement les deux adresses `VITE_HYPERSWITCH_*`.
6. **Profil et webhook** : section 4, adresse du webhook inchangée (`http://secondemand-backend:8000/api/payments/webhook/`, par le réseau Docker).
7. **Avec HTTPS** (`docker-compose.https.yml`) : utiliser les noms publics à la place des adresses `http://<IP_VM>:…`, sinon le navigateur bloque le contenu mixte.
   - `docker-compose.override.yml` de Hyperswitch : `ENV_SDK_URL=https://<SDK_DOMAIN>` et `ENV_BACKEND_URL=https://<API_DOMAIN>`, puis `docker compose up -d hyperswitch-web` (le SDK recompile au démarrage).
   - `.env` de la VM : `VITE_HYPERSWITCH_SDK_URL=https://<SDK_DOMAIN>` et `VITE_HYPERSWITCH_API_URL=https://<API_DOMAIN>`.
   - Contrôle : `curl -I https://<SDK_DOMAIN>/HyperLoader.js` répond 200. Une réponse 403 « Invalid Host header » signifie que nginx n'envoie pas `Host: localhost:9050` au SDK : recréer le conteneur nginx, qui ne lit sa configuration qu'au démarrage.
8. **Lancer** avec le fichier `docker-compose.hyperswitch.yml` (section 5). Le déploiement `cd-staging.yml` doit utiliser la même commande pour garder le paiement.

## 7. Vérifications

### Parcours de paiement (TP2 parties 2 et 3)

| Carte (date future, CVV quelconque) | Résultat attendu dans SecOnDemand |
|---|---|
| 4242 4242 4242 4242 | Paiement accepté, commande « payée », reçu émis |
| 4000 0000 0000 0002 | Refus affiché, commande toujours en attente |
| 4000 0000 0000 9987 / 9979 | Refus (carte perdue / volée) |
| 4000 0038 0000 0446 | Page 3-D Secure simulée, puis retour sur la mission |

À contrôler : la commande ne passe « payée » qu'après le webhook (journal du backend : `docker compose logs -f backend`), et le numéro de carte n'apparaît ni dans le journal du backend ni dans l'onglet Réseau vers `localhost:8088` (il part vers `localhost:8080`/`9050`, Q18).

### Faux webhook (TP2 partie 5, Q30 et Q31)

```bash
# Sans signature ou avec une autre clé : 400, la commande reste en attente.
curl -s -X POST http://localhost:8088/api/payments/webhook/ \
  -H "Content-Type: application/json" -H "X-Webhook-Signature-512: 00" \
  -d '{"event_id":"evt_faux","event_type":"payment_succeeded","content":{"object":{"payment_id":"pay_x"}}}'
```

Même signé avec la vraie clé, un faux webhook est ignoré (`{"status": "ignored"}`) : le backend relit le paiement auprès de Hyperswitch, qui ne le connaît pas ou ne le donne pas comme réussi.

### Script injecté et CSP (TP2 partie 4)

La CSP de `infra/nginx/nginx.conf.template` n'autorise les scripts et les iframes que depuis notre site et le SDK local. Dans la console du navigateur (F12), un script chargé depuis un autre domaine est bloqué (`violates the following Content Security Policy directive: "script-src …"`). Si le SDK lui-même est bloqué, ajouter la source indiquée par la console à la directive concernée (Q27).

### Remboursement (TP2 Q13)

Page admin de la mission → section *Remboursement* → motif → *Rembourser la commande*. Le remboursement apparaît dans **Operations → Refunds** du Control Center. Un second remboursement de la même commande est refusé (409) et tracé dans le journal d'audit.


Limite de l'installation locale : le SDK v0.135 n'enregistre pas le type de carte du paiement, et Hyperswitch refuse alors le remboursement (« Missing required param: payment_method_type »). Pour la démonstration, le compléter sur le paiement de test (dossier `hyperswitch`) :

```bash
docker compose exec pg psql -U db_user -d hyperswitch_db -c "UPDATE payment_attempt
  SET payment_method_type = 'credit'
  WHERE payment_id = '<pay_…>' AND status = 'charged' AND payment_method_type IS NULL;"
```

### Routage entre processeurs (TP2 partie 7)

Le routage se configure uniquement dans le Control Center (**Connectors → Payment Processors** pour ajouter `stripe_test`, **Workflow → Routing** pour les règles) : l'application n'a rien à changer. Le processeur utilisé apparaît dans **Operations → Payments**.

## 8. Contrôles de sécurité couverts

| Risque (TP2 partie 9) | Protection dans SecOnDemand | Menace |
|---|---|---|
| Vol des données de carte dans la page | Iframe du SDK, CSP | T18 |
| Périmètre PCI DSS étendu | Pas de formulaire direct : SAQ A | T18 |
| Faux avis de paiement | HMAC-SHA512, anti-rejeu, relecture par l'API | T04, T19 |
| Montant falsifié | Montant et devise lus dans la commande | T20 |
| Test de cartes volées | `card_testing_guard_config` (par carte et par IP) · anti-fraude applicatif par compte (`apps/payments/antifraude.py`) : 10 créations de paiement par heure, blocage 24 h après 5 paiements refusés, HTTP 429 et compteur `secondemand_paiement_antifraude_total` | T23 |
| Panne d'un processeur | Routage Hyperswitch, 503 et renvoi du webhook | T24 |
| Vol de la clé API secrète | Clé côté serveur, rotation | T21 |
| Remboursement abusif | Admin seulement, un par commande, audit | T22 |

Détail dans [THREAT_MODEL.md](../threat-model/THREAT_MODEL.md) et [TRACEABILITY.md](../threat-model/TRACEABILITY.md) ; rotation des clés dans [ROTATION_SECRETS.md](ROTATION_SECRETS.md).
