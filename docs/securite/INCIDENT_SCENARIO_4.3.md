# Scénario d'incident de sécurité — SecOnDemand (Tâche 4.3)

> **Version :** 1.0  
> **Date :** 2026-12-06  
> **Auteur :** P2 (Imane Arrach)  
> **Statut :** Prêt à exécuter (attend Grafana P1 — tâche 3.6)  
> **Référence :** `docs/securite/INCIDENT_RESPONSE.md`

---

## Objectif

Démontrer que la procédure de réponse aux incidents fonctionne de bout en bout sur un scénario réaliste : **tentative de credential stuffing suivie d'une compromission de compte client**.

Ce scénario couvre les menaces **T01** (credential stuffing) et **T02** (vol de token JWT) du modèle de menaces.

---

## Prérequis

- [ ] Application en cours d'exécution (`docker compose up`)
- [ ] Grafana accessible sur `http://localhost:3000` (P1 — tâche 3.6)
- [ ] Au moins un compte client créé avec une commande active
- [ ] Accès aux logs Docker (`docker compose logs backend`)

---

## Phase 1 — Injection de l'incident (simulation de l'attaque)

### 1.1 Préparer les comptes

```bash
# Compte victime (client légitime)
docker compose exec backend python manage.py shell -c "
from apps.accounts.models import User
User.objects.create_user(email='victime@test.local', password='MotDePasse123!')
print('Compte victime créé')
"
```

### 1.2 Simuler le credential stuffing (T01)

Envoyer 6 tentatives de connexion échouées en moins de 15 minutes :

```bash
for i in 1 2 3 4 5 6; do
  STATUS=$(curl -s -o /dev/null -w "%{http_code}" -X POST \
    http://localhost:8080/api/auth/connexion/ \
    -H "Content-Type: application/json" \
    -d "{\"email\":\"victime@test.local\",\"password\":\"mauvais_mdp_$i\"}")
  echo "Tentative $i : HTTP $STATUS"
  sleep 2
done
```

**Résultat attendu :** Tentatives 1-5 → 401, Tentative 6 → **429 Too Many Requests**

### 1.3 Vérifier la détection dans les logs

```bash
docker compose logs backend --tail=20 | grep -E "429|throttle|login|connexion"
```

---

## Phase 2 — Détection (via Grafana et logs)

### 2.1 Observer dans Grafana

> **Prérequis Grafana (P1 — tâche 3.6)**

1. Ouvrir `http://localhost:3000`
2. Tableau de bord SecOnDemand → chercher les métriques :
   - Pic de requêtes 401 sur `/api/auth/connexion/`
   - Requêtes 429 (rate limit déclenché)
3. **Screenshot du tableau de bord** → joindre au rapport

### 2.2 Lecture des logs Django

```bash
docker compose logs backend --since 10m --timestamps 2>&1 | \
  grep -E "401|429|connexion|Unauthorized" | head -20
```

---

## Phase 3 — Analyse et triage

### 3.1 Identifier l'IP source

```bash
docker compose logs nginx --since 10m --timestamps 2>&1 | \
  grep "connexion" | awk '{print $1}' | sort | uniq -c | sort -rn | head -5
```

### 3.2 Vérifier si le compte a été compromis

```bash
# Vérifier les tokens actifs pour le compte victime
docker compose exec backend python manage.py shell -c "
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
from apps.accounts.models import User
user = User.objects.get(email='victime@test.local')
tokens = OutstandingToken.objects.filter(user=user)
print(f'Tokens actifs : {tokens.count()}')
for t in tokens:
    print(f'  - créé le {t.created_at}, expire le {t.expires_at}')
"
```

### 3.3 Classifier l'incident

| Critère | Valeur |
|---------|--------|
| **Sévérité** | P3 (credential stuffing détecté et bloqué par rate limiting) |
| **Données exposées** | Aucune (rate limit a bloqué avant succès) |
| **Statut** | Contenu automatiquement |

---

## Phase 4 — Confinement

### 4.1 Invalider les tokens du compte victime (par précaution)

```bash
docker compose exec backend python manage.py shell -c "
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
from apps.accounts.models import User
user = User.objects.get(email='victime@test.local')
tokens = OutstandingToken.objects.filter(user=user)
count = 0
for t in tokens:
    _, created = BlacklistedToken.objects.get_or_create(token=t)
    if created:
        count += 1
print(f'{count} tokens invalidés')
"
```

### 4.2 Vérifier que le compte est toujours actif

```bash
docker compose exec backend python manage.py shell -c "
from apps.accounts.models import User
u = User.objects.get(email='victime@test.local')
print(f'is_active: {u.is_active}')
"
```

---

## Phase 5 — Rétablissement

### 5.1 Vérifier que le rate limiting se réinitialise après 15 minutes

```bash
# Après 15 min, tenter une connexion valide
curl -s -X POST http://localhost:8080/api/auth/connexion/ \
  -H "Content-Type: application/json" \
  -d '{"email":"victime@test.local","password":"MotDePasse123!"}' | python3 -c "import sys,json; d=json.load(sys.stdin); print('OK — token reçu' if 'access' in d else f'Erreur: {d}')"
```

**Résultat attendu :** `OK — token reçu`

### 5.2 Vérifier l'état des services

```bash
curl -s http://localhost:8080/api/health/ | python3 -c "import sys,json; print(json.load(sys.stdin))"
```

**Résultat attendu :** `{"status": "ok"}`

---

## Phase 6 — Clôture et rapport

### 6.1 Résumé de l'incident

| Champ | Valeur |
|-------|--------|
| **ID** | INC-20261206-001 |
| **Type** | Credential stuffing (T01) |
| **Sévérité** | P3 |
| **Détection** | Automatique (rate limiting Django) |
| **Durée** | < 5 minutes |
| **Données exposées** | Aucune |
| **Résolution** | Automatique (rate limiting) + invalidation préventive des tokens |

### 6.2 Ce que la démo démontre

| Mécanisme | Fonctionne ? |
|-----------|-------------|
| Rate limiting 5 tentatives / 15 min | ☐ Oui ☐ Non |
| HTTP 429 après dépassement | ☐ Oui ☐ Non |
| Invalidation manuelle des tokens JWT | ☐ Oui ☐ Non |
| Logs Django traçables | ☐ Oui ☐ Non |
| Métriques visibles dans Grafana | ☐ Oui ☐ Non (attend P1) |
| Health check nominal après incident | ☐ Oui ☐ Non |

---

## Variante : scénario paiement frauduleux (T04)

Si le temps le permet, démontrer aussi la protection anti-rejeu webhook :

```bash
# Envoyer deux fois le même event_id Stripe (rejeu)
PAYLOAD='{"id":"evt_test_replay","type":"payment_intent.succeeded","data":{"object":{"id":"pi_test","metadata":{"commande_id":"00000000-0000-0000-0000-000000000000"}}}}'

# Première fois : traité
curl -s -X POST http://localhost:8080/api/payments/webhook/ \
  -H "Content-Type: application/json" \
  -H "Stripe-Signature: t=1,v1=invalide" \
  -d "$PAYLOAD"

# Résultat attendu : {"detail": "Signature invalide."} (400)
# La vérification HMAC bloque avant même l'idempotence
```

---

## Références

- Procédure complète : `docs/securite/INCIDENT_RESPONSE.md`
- Modèle de menaces : `docs/threat-model/THREAT_MODEL.md` (T01, T02, T04)
- Fiche d'incident template : `docs/securite/INCIDENT_RESPONSE.md` §9
