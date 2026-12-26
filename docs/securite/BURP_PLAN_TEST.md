# Plan de test Burp Suite — SecOnDemand (Tâche 4.2)

> **Version :** 2.0 (section 3 réécrite pour le paiement Hyperswitch du TP2, campagne du 2026-12-19)  
> **Date :** 2026-12-06, mise à jour le 2026-12-19  
> **Testeur :** P2 (Imane Arrach)  
> **Cible :** http://localhost:8088 (local, `APP_PORT=8088` car Hyperswitch occupe le port 8080) / URL staging (VM de P4)  
> **Outil :** Burp Suite Community ou Professional ; rejouable par script :
> `docs/securite/campagne-4.2/campagne_burp.py` (sections 2 et 4) et
> `docs/securite/campagne-paiement/campagne_paiement.py` (section 3, paiement)

---

## 1. Configuration de Burp

### 1.1 Proxy
- Configurer le navigateur sur `127.0.0.1:8080` (proxy Burp)
- Intercepter tout le trafic vers `localhost:8080`

### 1.2 Comptes de test à créer

| Compte | Email | Rôle | Usage |
|--------|-------|------|-------|
| Client A | `client-a@test.local` | client | Propriétaire des ressources |
| Client B | `client-b@test.local` | client | Attaquant BOLA |
| Admin | `admin@test.local` | admin | Vérification escalade |

Créer via :
```bash
docker compose exec backend python manage.py shell -c "
from apps.accounts.models import User
for email, mdp, admin in [('client-a@test.local', 'TestA1234!', False),
                          ('client-b@test.local', 'TestB1234!', False),
                          ('admin@test.local', 'Admin1234!', True)]:
    if not User.objects.filter(email=email).exists():
        (User.objects.create_superuser if admin else User.objects.create_user)(email=email, password=mdp)
print('Comptes prêts')
"
```

> Chaque connexion compte dans le rate limit (5 requêtes / 15 min par IP, compteur commun aux workers et conservé
> au redémarrage) : faire le test 20 en dernier. Pour remettre le compteur à zéro sur une pile de test :
> `docker compose exec backend python manage.py shell -c "from django.core.cache import cache; cache.clear()"`.

### 1.3 Récupérer les tokens JWT

```bash
# Token Client A
curl -s -X POST http://localhost:8080/api/auth/connexion/ \
  -H "Content-Type: application/json" \
  -d '{"email":"client-a@test.local","password":"TestA1234!"}' | python3 -c "import sys,json; d=json.load(sys.stdin); print('ACCESS_A='+d['access'])"

# Token Client B
curl -s -X POST http://localhost:8080/api/auth/connexion/ \
  -H "Content-Type: application/json" \
  -d '{"email":"client-b@test.local","password":"TestB1234!"}' | python3 -c "import sys,json; d=json.load(sys.stdin); print('ACCESS_B='+d['access'])"
```

---

## 2. Scénarios de test — Autorisation (BOLA/IDOR)

### 2.1 Accès aux commandes d'un autre client (T11, API1)

**Objectif :** Client B ne peut pas lire/modifier les commandes de Client A.

| # | Requête | Token | Résultat attendu | Résultat réel |
|---|---------|-------|------------------|---------------|
| 1 | `GET /api/commandes/{id_commande_A}/` | Token B | 404 | 404 ✅ |
| 2 | `GET /api/payments/recus/{id_recu_A}/` | Token B | 404 | 404 ✅ |
| 3 | `POST /api/payments/create-payment-intent/` body `{"commande_id": "{id_commande_A}"}` | Token B | 404 | 404 ✅ |
| 4 | `GET /api/commandes/` | Token B | Liste vide ou commandes B uniquement | 200, commandes B uniquement ✅ |
| 5 | `GET /api/rapports/commandes/{id_commande_A}/` | Token B | 403 ou 404 | Non exécutable (aucun rapport déposable) |

**Procédure :**
1. Se connecter en tant que Client A, créer une commande (`POST /api/commandes/`
   `{"offre": "<uuid offre>", "perimetre_type": "domaine", "perimetre_valeur": "exemple.com"}`) → noter l'UUID.
   Le reçu (test 2) n'existe qu'après paiement, et le rapport (test 5) qu'après dépôt par l'admin :
   les préparer via le shell Django (voir `campagne_burp.py`).
2. Dans Burp Repeater, remplacer le token par celui de Client B
3. Rejouer la requête et vérifier le code HTTP

---

### 2.2 Escalade de privilège vers l'administration (T10)

**Objectif :** Un client ne peut pas accéder aux endpoints admin.

| # | Requête | Token | Résultat attendu | Résultat réel |
|---|---------|-------|------------------|---------------|
| 6 | `GET /api/commandes/admin/` | Token client | 403 | 403 ✅ |
| 7 | `POST /api/commandes/admin/{id}/transition/` body `{"etat": "cloturee"}` | Token client | 403 | 403 ✅ |
| 8 | `GET /api/audit/` | Token client | 403 | 403 ✅ |
| 9 | `POST /api/rapports/admin/commandes/{id_commande}/` (multipart `fichier`) | Token client | 403 | 403 ✅ |

---

### 2.3 Manipulation du montant de paiement (T17, EF-14)

**Objectif :** Le client ne peut pas modifier le montant facturé.

| # | Requête | Payload | Résultat attendu | Résultat réel |
|---|---------|---------|------------------|---------------|
| 10 | `POST /api/payments/create-payment-intent/` | `{"commande_id": "...", "amount": 1, "currency": "USD"}` | `amount` et `currency` ignorés : 201, et chez Hyperswitch (`GET /payments/{id}`) le montant et la devise sont ceux de la commande | 201, Hyperswitch : 650000 MAD ✅ (2026-12-19) |
| 11 | `POST /api/commandes/` | `{"offre": "...", "perimetre_type": "domaine", "perimetre_valeur": "...", "montant_centimes": 1}` | 400 `{"montant_centimes":["Champ non autorisé."]}` (champ refusé) | 400 ✅ |

---

### 2.4 Falsification de l'état d'une commande (T05, T09)

**Objectif :** Un client ne peut pas passer directement une commande à "payée".

| # | Requête | Payload | Résultat attendu | Résultat réel |
|---|---------|---------|------------------|---------------|
| 12 | `PATCH /api/commandes/{id}/` | `{"etat": "payee"}` | 405 (aucune modification possible côté client) | 405 ✅ |
| 13 | `PUT /api/commandes/{id}/` | `{"etat": "livree", ...}` | 405 | 405 ✅ |

---

## 3. Scénarios de test — Paiement Hyperswitch (TP2)

> Prérequis : Hyperswitch local lancé et SecOnDemand démarré avec `docker-compose.hyperswitch.yml`
> (`docs/securite/PAIEMENT_HYPERSWITCH.md`). Seules les cartes de test de Hyperswitch sont utilisées.
> Dans Burp, ajouter `localhost:8080` (API Hyperswitch) et `localhost:9050` (SDK) au périmètre pour voir
> le trajet des données de carte. Les tests 14 à 17 remplacent les anciens tests du webhook Stripe.

### 3.1 Création du paiement (T20, EF-14)

| # | Requête | Token | Résultat attendu | Résultat réel |
|---|---------|-------|------------------|---------------|
| 10 | Voir 2.3 (`amount` et `currency` falsifiés) | Client | Montant et devise de la commande chez Hyperswitch | ✅ |
| §5 | Réponse de `POST /api/payments/create-payment-intent/` | Client | Clés `client_secret` et `payment_id` seulement | ✅ |
| 24 | `POST /api/payments/create-payment-intent/` sur une commande déjà payée | Client | 400 | 400 ✅ |
| 25 | Même requête sans jeton | Aucun | 401 | 401 ✅ |
| 26 | `{"commande_id": "../../admin"}` | Client | 400 (UUID invalide) | 400 ✅ |

### 3.2 Parcours de paiement (T18)

| # | Procédure | Résultat attendu | Résultat réel |
|---|-----------|------------------|---------------|
| 27 | Payer avec 4242 4242 4242 4242 (SDK ou `POST localhost:8080/payments/{id}/confirm` avec la clé publique et le `client_secret`) | Hyperswitch `succeeded`, commande « payée » seulement après le webhook, reçu émis | ✅ |
| 28 | Payer avec 4000 0000 0000 0002 | Paiement `failed`, commande toujours en attente | ✅ |
| §5b | Chercher le numéro de carte dans l'historique Burp vers `localhost:8088` et dans `docker compose logs backend` | Absent (la carte ne part que vers 8080/9050 : SAQ A) | ✅ (journal du backend) |

### 3.3 Webhook signé HMAC-SHA512 (T04, T19)

En-tête : `X-Webhook-Signature-512` = HMAC-SHA512 hexadécimal du corps brut avec la *Payment Response Hash Key*.

| # | Requête | Résultat attendu | Résultat réel |
|---|---------|------------------|---------------|
| 14 | `POST /api/payments/webhook/` sans en-tête de signature | 400 `Signature invalide.` | 400 ✅ |
| 15 | Signature `00` | 400 | 400 ✅ |
| 15b | Signé avec une autre clé | 400 | 400 ✅ |
| 16 | Signature valide d'un corps, envoyée avec un corps modifié (`payment_failed` → `payment_succeeded`) | 400 | 400 ✅ |
| 17 | Même événement signé envoyé deux fois | 2e appel → `{"status":"already_processed"}` | ✅ |
| 29 | `payment_succeeded` signé avec la **vraie** clé, `payment_id` inconnu de Hyperswitch | `{"status":"ignored"}`, aucune livraison | ✅ (503 avant le correctif O-1) |
| 30 | `payment_succeeded` signé avec la vraie clé, citant un vrai paiement non confirmé et une autre commande | `{"status":"ignored"}`, commande en attente (Q31) | ✅ |
| 31 | `payment_succeeded` signé, `payment_id` = `../refunds` | `ignored`, aucun appel hors `/payments/{id}` | ✅ (503 avant le correctif O-1) |
| 32 | Corps JSON tronqué, correctement signé | 400 `Payload invalide.` | 400 ✅ |
| 33 | `refund_failed` signé avec un `refund_id` inconnu | 200 sans effet ; un `refund_id` connu est relu par `GET /refunds/{id}` | 200 ✅ (Vuln-08 corrigée) |

### 3.4 Remboursement administrateur (T22)

`POST /api/payments/admin/commandes/{id}/remboursement/` `{"motif": "..."}`

| # | Cas | Token | Résultat attendu | Résultat réel |
|---|-----|-------|------------------|---------------|
| 34 | Commande payée | Client propriétaire | 403 | 403 ✅ |
| 35 | Commande payée | Aucun | 401 | 401 ✅ |
| 36 | UUID inconnu | Admin | 404 | 404 ✅ |
| 37 | Commande non payée | Admin | 409 | 409 ✅ |
| 38 / 38b | Motif de 1 caractère / de 300 caractères | Admin | 400 | 400 ✅ |
| 39 | Commande payée | Admin | 201, remboursement visible dans *Operations → Refunds* | 201 ✅ |
| 40 | Même commande, deuxième demande | Admin | 409 | 409 ✅ |
| 41 | Deux demandes simultanées (Burp *Repeater → Send group in parallel*) | Admin | Un 201 et un 409 | `[201, 409]` ✅ |
| 42 | Journal d'audit, action `remboursement` | — | Succès et refus tracés | ✅ |

### 3.5 CSP et script injecté (T18, TP2 partie 4)

| # | Procédure | Résultat attendu | Résultat réel |
|---|-----------|------------------|---------------|
| 43 | En-tête `Content-Security-Policy` de `GET /` | `script-src` et `frame-src` limités au site et au SDK, `object-src 'none'`, `frame-ancestors 'none'`, pas de `unsafe-eval` | ✅ (`style-src` garde `'unsafe-inline'`) |
| 44 | Console du navigateur : injecter un script `cdn.jsdelivr.net`, un script en ligne, un `fetch`, une image et une iframe vers `example.com` | Tous bloqués (`securitypolicyviolation`) | 5/5 bloqués ✅ |

### 3.6 Test de cartes volées (T23, TP2 partie 8)

| # | Procédure | Résultat attendu | Résultat réel |
|---|-----------|------------------|---------------|
| 45 | 4 confirmations de 4000 0000 0000 0002 depuis la même IP (Burp Intruder) | Blocage après 3 essais (`card_ip_blocking_threshold = 3`) | `failed, failed, 400 IR_16, 400 IR_16` ✅ |

> Le test 45 bloque cette carte pour cette IP pendant une heure (`card_testing_guard_expiry`) :
> le lancer en dernier, ou passer `--sans-test-cartes` au script.

---

## 4. Scénarios de test — Authentification

### 4.1 Rate limiting sur la connexion (T01, T12)

**Objectif :** Après 5 tentatives échouées, le compte est temporairement bloqué.

| # | Procédure | Résultat attendu | Résultat réel |
|---|-----------|------------------|---------------|
| 20 | Envoyer jusqu'à 12 requêtes POST `/api/auth/connexion/` avec mauvais mdp en < 15 min | Échecs → **400** `{"detail":["Identifiants incorrects."]}` (pas 401), puis 429 à la 6e requête | 429 à la 7e ❌ |
| 20b | Pendant le 429, 3 requêtes avec un `X-Forwarded-For` différent (203.0.113.1, .2, .3) | 429 maintenu | 400 ❌ (contournement) |

> Avec 2 workers gunicorn et `LocMemCache`, chaque worker compte ses propres requêtes : en l'état, le 429
> arrive entre la 6e et la 11e requête. Le résultat attendu reste la 6e (exigence ENF-S02).

**Dans Burp Intruder :**
- Configurer Intruder sur `POST /api/auth/connexion/`
- Payload : liste de mots de passe incorrects (12 items), une requête par seconde
- Noter la requête qui retourne le premier 429
- Test 20b : ajouter un en-tête `X-Forwarded-For` avec une IP différente à chaque requête

### 4.2 Accès sans token JWT

| # | Requête | Résultat attendu | Résultat réel |
|---|---------|------------------|---------------|
| 21 | `GET /api/commandes/` sans Authorization | 401 | 401 ✅ |
| 22 | `POST /api/chat/` sans Authorization | 401 | 401 ✅ |

---

## 5. Checklist finale avant rapport

- [ ] Tous les tests BOLA retournent 404 (pas 403, pour ne pas révéler l'existence)
- [ ] Aucun endpoint admin accessible depuis un token client
- [ ] Webhook rejette systématiquement les signatures invalides, et un webhook signé n'est cru qu'après relecture par l'API Hyperswitch
- [ ] Rate limiting actif sur `/api/auth/connexion/`
- [ ] Les montants sont toujours calculés côté serveur
- [ ] Aucune donnée de carte ne transite par nos serveurs (vérifier dans Burp que seul `client_secret` est transmis)
- [ ] Remboursement : admin seulement, un par commande, même en parallèle
- [ ] CSP : un script ou une iframe d'un autre domaine est bloqué

---

## 6. Template de rapport (à remplir après la campagne)

Voir `docs/securite/BURP_RAPPORT.md`
