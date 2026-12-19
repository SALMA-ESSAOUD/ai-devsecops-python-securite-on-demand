# Plan de test Burp Suite — SecOnDemand (Tâche 4.2)

> **Version :** 1.1 (routes et résultats attendus corrigés après la campagne du 2026-12-18)  
> **Date :** 2026-12-06  
> **Testeur :** P2 (Imane Arrach)  
> **Cible :** http://localhost:8080 (local) / URL staging (quand P4 livre 3.5)  
> **Outil :** Burp Suite Community ou Professional ; rejouable par script : `docs/securite/campagne-4.2/campagne_burp.py`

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

> Chaque connexion compte dans le rate limit (5 requêtes / 15 min par IP et par worker) :
> faire le test 20 en dernier, ou redémarrer le backend avant (`docker compose restart backend`).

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
| 10 | `POST /api/payments/create-payment-intent/` | `{"commande_id": "...", "amount": 1}` | Champ `amount` ignoré, montant serveur utilisé (201 avec `client_secret`) | Non exécutable (Stripe non configuré : 503) |
| 11 | `POST /api/commandes/` | `{"offre": "...", "perimetre_type": "domaine", "perimetre_valeur": "...", "montant_centimes": 1}` | 400 `{"montant_centimes":["Champ non autorisé."]}` (champ refusé) | 400 ✅ |

---

### 2.4 Falsification de l'état d'une commande (T05, T09)

**Objectif :** Un client ne peut pas passer directement une commande à "payée".

| # | Requête | Payload | Résultat attendu | Résultat réel |
|---|---------|---------|------------------|---------------|
| 12 | `PATCH /api/commandes/{id}/` | `{"etat": "payee"}` | 405 (aucune modification possible côté client) | 405 ✅ |
| 13 | `PUT /api/commandes/{id}/` | `{"etat": "livree", ...}` | 405 | 405 ✅ |

---

## 3. Scénarios de test — Paiement Stripe

### 3.1 Webhook sans signature (T04)

**Objectif :** Le webhook rejette les requêtes sans signature HMAC valide.

| # | Requête | En-tête | Résultat attendu | Résultat réel |
|---|---------|---------|------------------|---------------|
| 14 | `POST /api/payments/webhook/` | Sans `Stripe-Signature` | 400 `{"detail":"Signature invalide."}` | 400 ✅ |
| 15 | `POST /api/payments/webhook/` | `Stripe-Signature: t=1,v1=invalide` | 400 `{"detail":"Signature invalide."}` | 400 ✅ |
| 16 | `POST /api/payments/webhook/` | Signature valide (`t=…,v1=HMAC-SHA256(secret, "t.payload")`) mais payload modifié | 400 | Non exécutable (`STRIPE_WEBHOOK_SECRET` non transmis au backend) |

### 3.2 Rejeu de webhook (T04)

**Objectif :** Un event_id déjà traité est rejeté (idempotence).

| # | Procédure | Résultat attendu | Résultat réel |
|---|-----------|------------------|---------------|
| 17 | Envoyer deux fois le même event_id Stripe valide | Deuxième appel → `{"status": "already_processed"}` | Non exécutable (même raison) |

### 3.3 Accès aux reçus sans authentification

| # | Requête | Token | Résultat attendu | Résultat réel |
|---|---------|-------|------------------|---------------|
| 18 | `GET /api/payments/recus/` | Aucun | 401 | 401 ✅ |
| 19 | `GET /api/payments/recus/{id}/` | Aucun | 401 | 401 ✅ |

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
- [ ] Webhook rejette systématiquement les signatures invalides
- [ ] Rate limiting actif sur `/api/auth/connexion/`
- [ ] Les montants sont toujours calculés côté serveur
- [ ] Aucune donnée de carte ne transite par nos serveurs (vérifier dans Burp que seul `client_secret` est transmis)

---

## 6. Template de rapport (à remplir après la campagne)

Voir `docs/securite/BURP_RAPPORT.md`
