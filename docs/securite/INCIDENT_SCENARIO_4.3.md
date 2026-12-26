# Scénario d'incident de sécurité — SecOnDemand (Tâche 4.3)

> **Version :** 1.3 (écarts 2 à 6 mis à jour)  
> **Date :** 2026-12-06 (exécutions : 2026-12-18 et 2026-12-26)  
> **Auteur :** P2 (Imane Arrach)  
> **Statut :** Exécuté le 2026-12-18 sur la stack locale (commit bfcc939) ; attaque rejouée le 2026-12-26 pour les captures Grafana  
> **Référence :** `docs/securite/INCIDENT_RESPONSE.md`

---

## Objectif

Démontrer que la procédure de réponse aux incidents fonctionne de bout en bout sur un scénario réaliste : **tentative de credential stuffing suivie d'une compromission de compte client**.

Ce scénario couvre les menaces **T01** (credential stuffing) et **T02** (vol de token JWT) du modèle de menaces.

---

## Prérequis

- [x] Application en cours d'exécution (`docker compose up -d --build`)
- [x] Grafana accessible sur `http://localhost:3000`
- [x] Au moins un compte client créé (`victime@test.local`, sans commande : non nécessaire au scénario)
- [x] Accès aux logs Docker (`docker compose logs backend`)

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

Envoyer 12 tentatives de connexion échouées en moins de 15 minutes :

```bash
for i in $(seq 1 12); do
  STATUS=$(curl -s -o /dev/null -w "%{http_code}" -X POST \
    http://localhost:8080/api/auth/connexion/ \
    -H "Content-Type: application/json" \
    -d "{\"email\":\"victime@test.local\",\"password\":\"mauvais_mdp_$i\"}")
  echo "Tentative $i : HTTP $STATUS"
  sleep 1
done
```

**Résultat attendu :** les premières tentatives → **400** `{"detail":["Identifiants incorrects."]}`
(l'API renvoie 400, pas 401), puis **429 Too Many Requests** à partir d'une tentative
située **entre la 6e et la 11e**.

> Pourquoi pas exactement à la 6e ? `LoginRateThrottle` (5 requêtes / 900 s) stocke son
> compteur dans le cache `LocMemCache`, propre à chaque processus. Le backend tourne avec
> **2 workers gunicorn** : chaque worker compte ses propres 5 requêtes, donc jusqu'à 10
> requêtes peuvent passer avant le blocage. Une connexion réussie juste avant compte aussi.
>
> **Depuis la PR 48**, le cache est partagé entre les workers : le 429 arrive dès la 6e tentative
> (vérifié le 2026-12-26).

### 1.3 Vérifier la détection dans les logs

```bash
docker compose logs backend --tail=20 | grep -E "429|400|Too Many Requests|connexion"
```

---

## Phase 2 — Détection (via Grafana et logs)

### 2.1 Observer dans Grafana

> **Prérequis Grafana (P1 — tâche 3.6)**

1. Ouvrir `http://localhost:3000`
2. Tableau de bord SecOnDemand → panneau **« Tentatives de connexion »** :
   - requête : `increase(secondemand_auth_login_total[5m])`, série `result="echec"` ;
   - le pic d'échecs doit apparaître (la valeur est sous-estimée, voir écart 5) ;
   - les réponses 429 n'ont pas de métrique dédiée : on peut les voir dans le panneau
     « Erreurs 4xx / 5xx » (`django_http_responses_total_by_status_view_method_total`).
3. **Screenshot du tableau de bord** → joindre au rapport

### 2.2 Lecture des logs Django

```bash
docker compose logs backend --since 10m --timestamps 2>&1 | \
  grep -E "400|429|connexion|Bad Request|Too Many Requests" | head -20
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
| **Sévérité** | P2 (credential stuffing détecté, mais le rate limiting peut être contourné — voir écart 3) |
| **Données exposées** | Aucune pendant l'exercice (le mot de passe n'a pas été trouvé) |
| **Statut** | Contenu partiellement : blocage contournable, invalidation manuelle des jetons nécessaire |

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

> Lors de l'exécution du 2026-12-18, on n'a pas attendu 15 minutes : `docker compose restart backend`
> vide le cache en mémoire et lève le blocage (ce qui montre aussi que le compteur ne survit pas
> à un redémarrage).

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
| **ID** | INC-20261218-001 |
| **Type** | Credential stuffing (T01) |
| **Sévérité** | P2 (relevée de P3 : contournement du rate limiting possible) |
| **Détection** | Partielle : journal d'audit et logs complets ; métriques Grafana sous-estimées ; 429 non journalisés |
| **Durée** | < 5 minutes (exercice du 2026-12-18, 21:01:33 → 21:02:13 UTC) |
| **Données exposées** | Aucune |
| **Résolution** | Rate limiting (contournable) + invalidation préventive des jetons ; actions correctives ci-dessous |

### 6.2 Ce que la démo démontre

| Mécanisme | Fonctionne ? |
|-----------|-------------|
| Rate limiting 5 tentatives / 15 min | ☐ Oui ☒ Non — non conforme : 429 à la 9e tentative (2 workers), contournable par `X-Forwarded-For` |
| HTTP 429 après dépassement | ☒ Oui ☐ Non — tentatives 9 à 12 |
| Invalidation manuelle des tokens JWT | ☒ Oui ☐ Non — « 1 tokens invalidés » |
| Logs Django traçables | ☒ Oui ☐ Non — backend + nginx, avec horodatage (échecs en double dans l'audit) |
| Métriques visibles dans Grafana | ☒ Oui ☐ Non — mais sous-estimées (4 échecs comptés sur 11) |
| Health check nominal après incident | ☒ Oui ☐ Non — `{"status":"ok"}` |

- [x] **Preuves : captures Grafana** (2026-12-26), voir « Nouvelle exécution » ci-dessous. Le tableau ci-dessus décrit l'exécution du 2026-12-18.

---

## Variante : scénario paiement frauduleux (T04)

Si le temps le permet, démontrer aussi la protection anti-rejeu webhook :

```bash
# Envoyer un faux avis de paiement Hyperswitch
PAYLOAD='{"event_id":"evt_test_replay","event_type":"payment_succeeded","content":{"object":{"payment_id":"pay_test"}}}'

# Avec une fausse signature
curl -s -X POST http://localhost:8080/api/payments/webhook/ \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Signature-512: 00" \
  -d "$PAYLOAD"

# Résultat attendu : {"detail": "Signature invalide."} (400)
# La vérification HMAC bloque avant même l'idempotence

# Sans en-tête X-Webhook-Signature-512 : même résultat attendu (400)
curl -s -X POST http://localhost:8080/api/payments/webhook/ \
  -H "Content-Type: application/json" \
  -d "$PAYLOAD"
```

---

## Résultats de l'exécution (2026-12-18)

Stack locale `docker compose`, commit `bfcc939`, 2 workers gunicorn, cache `LocMemCache`.
Sorties brutes complètes : `.agents/incident-4.3-sorties.txt` (fichier local non versionné, jetons masqués).

| Phase | Attendu | Obtenu | Preuve (extrait) |
|-------|---------|--------|------------------|
| 1.1 Compte victime | Compte créé | OK | `ok` |
| Connexion valide initiale | 200 + `access`/`refresh` | OK | `HTTP 200 — clés: ['access', 'refresh']` |
| 1.2 Credential stuffing | 400 puis 429 | 400 aux tentatives 1-8, 429 aux tentatives 9-12 | `Tentative 8 : HTTP 400 — {"detail":["Identifiants incorrects."]}` / `Tentative 9 : HTTP 429 — {"detail":"Requête ralentie. Disponible à nouveau dans 894 secondes."}` |
| Contournement `X-Forwarded-For` (pendant le 429) | 429 maintenu | **400** aux 3 tentatives → contournement réussi | `XFF 203.0.113.1 : HTTP 400 — {"detail":["Identifiants incorrects."]}` |
| 2.1 Métriques | Pic d'échecs visible | Visible mais sous-estimé | `secondemand_auth_login_total{result="echec"} 4.0` (11 échecs réels) ; série scrapée par Prometheus (job `django-backend`) |
| 2.2 Logs backend | 400 et 429 tracés | OK | `"POST /api/auth/connexion/ HTTP/1.1" 429 72` |
| Journal d'audit | 1 entrée par échec | 2 entrées par échec ; IP falsifiée enregistrée ; 429 absents | `echec_connexion echec 203.0.113.1 email victime@test.local` (+ doublon sans `target_id`) |
| 3.1 IP source (nginx) | IP de l'attaquant | `172.20.0.1` (hôte Docker) ; l'XFF injecté apparaît dans le dernier champ | `... 400 39 "-" "curl/8.19.0" "203.0.113.1"` |
| 3.2 Jetons actifs | Liste des jetons | 1 jeton | `Tokens actifs : 1` (créé 21:01:36, expire 2026-12-25) |
| 4.1 Invalidation | Jetons blacklistés | OK | `1 tokens invalidés` |
| 4.2 Compte actif | `is_active: True` | OK | `is_active: True` |
| 5.1 Rétablissement | Connexion OK après la fenêtre | 200 après `restart backend` ; **200 aussi pendant la fenêtre** (requête servie par le worker non bloqué) | `HTTP 200 — clés: ['access', 'refresh']` |
| 5.2 Santé | `{"status":"ok"}` | OK | `{"status":"ok"} HTTP 200` |
| Variante T04 (signature invalide) | 400 | OK | `{"detail":"Signature invalide."} HTTP 400` |
| Variante T04 (sans signature) | 400 | OK | `{"detail":"Signature invalide."} HTTP 400` |

---

## Nouvelle exécution (2026-12-26) : captures Grafana

La phase 1.2 a été rejouée sur la stack locale (port 8088) de 16:10:33 à 16:11:19 UTC, avec le compte
`victime@test.local`. Le tableau de bord provisionné du projet a été ouvert dans une instance Grafana temporaire, en
lecture seule, reliée au même Prometheus. L'image du backend datait du 2026-12-20.

| Mesure | Résultat |
|--------|----------|
| Tentatives 1 à 5 | 400 `Identifiants incorrects.` |
| Tentatives 6 à 12 | 429, bloquées par la limite de connexion |
| `secondemand_auth_login_total{result="echec"}` | 5 : tous les échecs traités sont comptés (4 sur 11 le 2026-12-18) |
| `increase(secondemand_auth_login_total[5m])` | environ 5,2 (Prometheus extrapole, d'où la valeur non entière) |
| Alerte « Bourrage d'identifiants (T01) » | **Non déclenchée** |

![Panneau « Tentatives de connexion » pendant l'attaque](incident-4.3/captures/grafana-tentatives-connexion.png)

![Tableau de bord SecOnDemand pendant l'attaque](incident-4.3/captures/grafana-tableau-de-bord.png)

La courbe 429 reste à 0 alors que 7 requêtes ont été bloquées : elles sont toutes arrivées entre deux lectures de
Prometheus, qui ne voit donc pas d'augmentation. Le compteur brut vaut bien 7.

**Pourquoi l'alerte ne s'est pas déclenchée :** elle demande plus de 10 échecs en 5 minutes, et les requêtes bloquées
en 429 ne sont pas comptées. Une seule adresse IP, arrêtée après 5 échecs, ne peut donc pas l'atteindre. L'alerte vise
une attaque répartie sur plusieurs adresses (écart 7).

---

## Retour d'expérience et actions correctives

| # | Écart constaté | Menace | Propriétaire proposé | Action |
|---|----------------|--------|----------------------|--------|
| 1 | Échec de connexion renvoyé en **400** et non 401 (document faux) | T01 | P2 (doc) | Corrigé dans ce document (v1.1) |
| 2 | Cache `LocMemCache` par worker : 429 entre la 6e et la 11e tentative, connexion acceptée pendant le blocage, compteur remis à zéro au redémarrage | T01 | P4 (`config/settings`, infra) | Corrigé : cache partagé en base (`DatabaseCache`), commun à tous les workers (PR 48) |
| 3 | **Contournement du rate limiting** en changeant `X-Forwarded-For` : la clé du throttle est la chaîne XFF fournie par le client (`NUM_PROXIES` non défini, nginx conserve la valeur du client) ; l'IP falsifiée est aussi écrite dans le journal d'audit | T01 | P4 (nginx), P1 (`apps/auth`) | Corrigé : `NUM_PROXIES` dans `REST_FRAMEWORK` et pour le journal d'audit, verrouillage par compte (PR 48, puis PR 138 pour le HTTPS) ; test Burp 20b conforme |
| 4 | Double écriture d'audit des échecs (`apps/audit/signals.py` + `apps/auth/views.py:83`) ; requêtes bloquées en 429 non journalisées | T01 | P1 | Corrigé pour la double écriture : une seule entrée par échec (`apps/audit/signals.py`). Les 429 par IP ne sont pas dans le journal d'audit, mais ils sont comptés dans Prometheus (voir l'écart 7) |
| 5 | Métriques par worker (`prometheus_client` sans mode multiprocess) : 4 échecs comptés sur 11 ; aucun compteur des 429 | T01 | P1 | Corrigé : mode multiprocess (`backend/gunicorn.conf.py`) ; compteur des 429 ajouté (écart 7) |
| 6 | Healthcheck du conteneur `web` en échec (`wget: can't connect to remote host: Connection refused`), alors que le front répond | — | P4 | Corrigé : le test vise `127.0.0.1:8080` (`web/Dockerfile`, commit `5ac6249`) |
| 7 | Une attaque depuis une seule IP est bloquée, mais ne déclenche aucune alerte : les 429 ne sont pas comptés (constaté le 2026-12-26) | T01 | P1 | Corrigé : compteur `secondemand_auth_login_total{result="bloque"}`, inclus dans l'alerte T01 (test `test_mfa_attente_et_blocages.py`) |

---

## Références

- Procédure complète : `docs/securite/INCIDENT_RESPONSE.md`
- Modèle de menaces : `docs/threat-model/THREAT_MODEL.md` (T01, T02, T04)
- Fiche d'incident template : `docs/securite/INCIDENT_RESPONSE.md` §9
