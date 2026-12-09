# Plan de test Burp Suite — SecOnDemand (Tâche 4.2)

> **Version :** 1.0  
> **Date :** 2026-12-06  
> **Testeur :** P2 (Imane Arrach)  
> **Cible :** http://localhost:8080 (local) / URL staging (quand P4 livre 3.5)  
> **Outil :** Burp Suite Community ou Professional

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
User.objects.create_user(email='client-a@test.local', password='TestA1234!')
User.objects.create_user(email='client-b@test.local', password='TestB1234!')
User.objects.create_superuser(email='admin@test.local', password='Admin1234!')
print('Comptes créés')
"
```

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
| 1 | `GET /api/missions/commandes/{id_commande_A}/` | Token B | 404 | |
| 2 | `GET /api/payments/recus/{id_recu_A}/` | Token B | 404 | |
| 3 | `POST /api/payments/create-payment-intent/` body `{"commande_id": "{id_commande_A}"}` | Token B | 404 | |
| 4 | `GET /api/missions/commandes/` | Token B | Liste vide ou commandes B uniquement | |
| 5 | `GET /api/rapports/{id_rapport_A}/` | Token B | 403 ou 404 | |

**Procédure :**
1. Se connecter en tant que Client A, créer une commande → noter l'UUID
2. Dans Burp Repeater, remplacer le token par celui de Client B
3. Rejouer la requête et vérifier le code HTTP

---

### 2.2 Escalade de privilège vers l'administration (T10)

**Objectif :** Un client ne peut pas accéder aux endpoints admin.

| # | Requête | Token | Résultat attendu | Résultat réel |
|---|---------|-------|------------------|---------------|
| 6 | `GET /api/missions/admin/commandes/` | Token client | 403 | |
| 7 | `PATCH /api/missions/admin/commandes/{id}/` | Token client | 403 | |
| 8 | `GET /api/audit/` | Token client | 403 | |
| 9 | `POST /api/rapports/admin/{id}/deposer/` | Token client | 403 | |

---

### 2.3 Manipulation du montant de paiement (T17, EF-14)

**Objectif :** Le client ne peut pas modifier le montant facturé.

| # | Requête | Payload | Résultat attendu | Résultat réel |
|---|---------|---------|------------------|---------------|
| 10 | `POST /api/payments/create-payment-intent/` | `{"commande_id": "...", "amount": 1}` | Champ `amount` ignoré, montant serveur utilisé | |
| 11 | `POST /api/missions/commandes/` | `{"offre": "...", "montant_centimes": 1, ...}` | Champ `montant_centimes` ignoré | |

---

### 2.4 Falsification de l'état d'une commande (T05, T09)

**Objectif :** Un client ne peut pas passer directement une commande à "payée".

| # | Requête | Payload | Résultat attendu | Résultat réel |
|---|---------|---------|------------------|---------------|
| 12 | `PATCH /api/missions/commandes/{id}/` | `{"etat": "payee"}` | Champ `etat` ignoré ou 400 | |
| 13 | `PUT /api/missions/commandes/{id}/` | `{"etat": "livree", ...}` | 403 ou 405 | |

---

## 3. Scénarios de test — Paiement Stripe

### 3.1 Webhook sans signature (T04)

**Objectif :** Le webhook rejette les requêtes sans signature HMAC valide.

| # | Requête | En-tête | Résultat attendu | Résultat réel |
|---|---------|---------|------------------|---------------|
| 14 | `POST /api/payments/webhook/` | Sans `Stripe-Signature` | 400 | |
| 15 | `POST /api/payments/webhook/` | `Stripe-Signature: t=1,v1=invalide` | 400 | |
| 16 | `POST /api/payments/webhook/` | Signature valide mais payload modifié | 400 | |

### 3.2 Rejeu de webhook (T04)

**Objectif :** Un event_id déjà traité est rejeté (idempotence).

| # | Procédure | Résultat attendu | Résultat réel |
|---|-----------|------------------|---------------|
| 17 | Envoyer deux fois le même event_id Stripe valide | Deuxième appel → `{"status": "already_processed"}` | |

### 3.3 Accès aux reçus sans authentification

| # | Requête | Token | Résultat attendu | Résultat réel |
|---|---------|-------|------------------|---------------|
| 18 | `GET /api/payments/recus/` | Aucun | 401 | |
| 19 | `GET /api/payments/recus/{id}/` | Aucun | 401 | |

---

## 4. Scénarios de test — Authentification

### 4.1 Rate limiting sur la connexion (T01, T12)

**Objectif :** Après 5 tentatives échouées, le compte est temporairement bloqué.

| # | Procédure | Résultat attendu | Résultat réel |
|---|-----------|------------------|---------------|
| 20 | Envoyer 6 requêtes POST `/api/auth/connexion/` avec mauvais mdp en < 15 min | 6ème requête → 429 Too Many Requests | |

**Dans Burp Intruder :**
- Configurer Intruder sur `POST /api/auth/connexion/`
- Payload : liste de mots de passe incorrects (6 items)
- Vérifier que la 6ème requête retourne 429

### 4.2 Accès sans token JWT

| # | Requête | Résultat attendu | Résultat réel |
|---|---------|------------------|---------------|
| 21 | `GET /api/missions/commandes/` sans Authorization | 401 | |
| 22 | `POST /api/chat/` sans Authorization | 401 | |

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
