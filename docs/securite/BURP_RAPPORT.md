# Rapport de campagne Burp Suite — SecOnDemand (Tâche 4.2)

> **Version :** 1.1 — Campagne exécutée  
> **Date de la campagne :** 2026-12-18 (23:30 UTC-7)  
> **Testeur :** P2 (Imane Arrach)  
> **Environnement :** ☒ Local (`localhost:8080`, `docker compose`) ☐ Staging  
> **Version de l'appli :** commit `4086dc7` (`origin/main`) — le code backend est identique à `bfcc939`, version des images testées  
> **Méthode :** les 22 tests du plan (`BURP_PLAN_TEST.md`, routes corrigées) ont été **rejoués par script**
> (`docs/securite/campagne-4.2/campagne_burp.py`, équivalent Burp Repeater / Intruder), avec des contrôles en plus :
> 20b (contournement par `X-Forwarded-For`), 23 (MFA imposé à la connexion, ajouté à 23:41 après redémarrage du backend)
> et la checklist §5 (réponse de création de PaymentIntent).
> Résultats bruts : `docs/securite/campagne-4.2/resultats-2026-12-18.json` (aucun jeton ni secret).

- [ ] **Captures Burp à joindre par Imane** (Repeater : tests 1, 3, 11, 15 ; Intruder : tests 20 et 20b)

---

## 1. Résumé exécutif

| Catégorie | Critique | Élevé | Moyen | Faible | Info |
|-----------|:--------:|:-----:|:-----:|:------:|:----:|
| Autorisation | | | | | 1 |
| Paiement | | | | 1 | 1 |
| Authentification | | 2 | 1 | | |
| Exploitation (hors plan) | | | 1 | | |
| **Total** | 0 | 2 | 2 | 1 | 2 |

Sur les 22 tests du plan : **17 conformes, 1 non conforme (test 20), 4 non exécutables (5, 10, 16, 17)**.
Contrôles en plus : 20b et 23 non conformes, 16b conforme, §5 non exécutable.

**Verdict global :** ☐ Conforme ☐ Non-conformités mineures ☒ Non-conformités bloquantes
(MFA non imposé à la connexion, et rate limit de connexion contournable, déjà relevé dans le scénario d'incident 4.3)

Les contrôles d'autorisation (BOLA, escalade de privilège, falsification d'état, montant de commande) tiennent
tous. Les contrôles positifs C1 et C2 (le client A lit bien sa commande et son reçu, HTTP 200) montrent que les 404
reçus par le client B viennent bien du contrôle d'accès et non d'identifiants faux.

---

## 2. Résultats détaillés

### 2.1 BOLA / IDOR

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 1 | `GET /api/commandes/{A}/` avec le jeton B | 404 `{"detail":"Non trouvé."}` | ☒ Oui ☐ Non | |
| 2 | `GET /api/payments/recus/{reçu A}/` avec le jeton B | 404 `No Recu matches the given query.` | ☒ Oui ☐ Non | Message par défaut de Django : nom du modèle visible (Vuln-05) |
| 3 | `POST /api/payments/create-payment-intent/` sur la commande A avec le jeton B | 404 `No Commande matches the given query.` | ☒ Oui ☐ Non | Idem (Vuln-05) |
| 4 | `GET /api/commandes/` avec le jeton B | 200, 1 commande (celle de B), aucune de A | ☒ Oui ☐ Non | |
| 5 | `GET /api/rapports/commandes/{A}/` avec le jeton B | 404 | ☐ Oui ☐ Non — **non exécutable** | Aucun rapport n'a pu être déposé (Vuln-03) : le 404 ne prouve pas le contrôle d'accès |

### 2.2 Escalade de privilège

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 6 | `GET /api/commandes/admin/` avec un jeton client | 403 | ☒ Oui ☐ Non | |
| 7 | `POST /api/commandes/admin/{id}/transition/` `{"etat":"cloturee"}` avec un jeton client | 403 | ☒ Oui ☐ Non | Route réelle de changement d'état (pas de `PATCH` sur `admin/{id}/`) |
| 8 | `GET /api/audit/` avec un jeton client | 403 | ☒ Oui ☐ Non | |
| 9 | `POST /api/rapports/admin/commandes/{id}/` avec un jeton client | 403 | ☒ Oui ☐ Non | |

### 2.3 Manipulation du montant

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 10 | `amount: 1` dans la création de PaymentIntent | 503 (Stripe non configuré) | ☐ Oui ☐ Non — **non exécutable** | Lecture du code : le montant vient de `commande.montant_centimes`, `amount` est ignoré. Le 503 renvoie le message brut de Stripe (Vuln-04) |
| 11 | `montant_centimes: 1` dans `POST /api/commandes/` | 400 `{"montant_centimes":["Champ non autorisé."]}` | ☒ Oui ☐ Non | Champ refusé (StrictFieldsMixin) |

### 2.4 Falsification d'état

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 12 | `PATCH /api/commandes/{A}/` `{"etat":"payee"}` | 405 | ☒ Oui ☐ Non | |
| 13 | `PUT /api/commandes/{A}/` `{"etat":"livree", …}` | 405 | ☒ Oui ☐ Non | |

### 2.5 Webhook Stripe

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 14 | Webhook sans `Stripe-Signature` | 400 `Signature invalide.` | ☒ Oui ☐ Non | |
| 15 | Webhook avec `Stripe-Signature: t=1,v1=invalide` | 400 `Signature invalide.` | ☒ Oui ☐ Non | |
| 16 | Signature valide, payload modifié | — | ☐ Oui ☐ Non — **non exécutable** | `STRIPE_WEBHOOK_SECRET` vide : `docker-compose.yml` ne le transmet pas au backend (Vuln-06) |
| 16b | Événement signé avec un secret **vide** | 400 `Signature invalide.` | ☒ Oui ☐ Non | Pas d'acceptation par défaut quand le secret manque (échec fermé) |
| 17 | Rejeu du même `event_id` | — | ☐ Oui ☐ Non — **non exécutable** | Même raison que le test 16 ; l'idempotence reste couverte par les tests unitaires |

### 2.6 Authentification

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 18 | `GET /api/payments/recus/` sans jeton | 401 | ☒ Oui ☐ Non | |
| 19 | `GET /api/payments/recus/{id}/` sans jeton | 401 | ☒ Oui ☐ Non | |
| 20 | 12 mauvais mots de passe max, 1 s d'intervalle | `[400, 400, 400, 400, 400, 400, 429]` : 429 à la **7e** | ☐ Oui ☒ Non | 429 attendu à la 6e ; compteur par worker (Vuln-02) |
| 20b | 3 tentatives avec `X-Forwarded-For` 203.0.113.1/.2/.3 pendant le 429 | `[400, 400, 400]` | ☐ Oui ☒ Non | Rate limit contourné (Vuln-01) |
| 21 | `GET /api/commandes/` sans jeton | 401 | ☒ Oui ☐ Non | |
| 22 | `POST /api/chat/` sans jeton | 401 | ☒ Oui ☐ Non | |
| 23 | Connexion par mot de passe seul d'un compte au TOTP confirmé (`client-b`), puis `GET /api/auth/moi/` | 200 avec `access` et `refresh` ; `/api/auth/moi/` → 200 | ☐ Oui ☒ Non | MFA contourné (Vuln-07) |

### 2.7 Checklist finale (§5 du plan)

| Point | Résultat |
|-------|----------|
| Tests BOLA → 404 (et pas 403) | ☒ Oui (tests 1 à 4) ; test 5 non exécutable |
| Aucun endpoint admin accessible avec un jeton client | ☒ Oui (tests 6 à 9) |
| Webhook : signatures invalides rejetées | ☒ Oui (14, 15, 16b) ; signature valide non testable (16, 17) |
| Rate limiting actif sur `/api/auth/connexion/` | ☐ Partiel : actif mais contournable et réparti par worker |
| Montants calculés côté serveur | ☒ Oui pour la commande (11) ; PaymentIntent vérifié par lecture du code seulement (10) |
| Seul `client_secret` transmis (pas de donnée de carte) | ☐ Non exécutable (Stripe non configuré). Par lecture du code, la réponse contient `client_secret` et `payment_intent_id`, aucun montant ni donnée de carte |

---

## 3. Vulnérabilités identifiées

### Vuln-01 : Contournement du rate limit de connexion par `X-Forwarded-For`

| Champ | Valeur |
|-------|--------|
| **Sévérité** | Élevé |
| **Test #** | 20b |
| **Endpoint** | `POST /api/auth/connexion/` |
| **Description** | `LoginRateThrottle` identifie le client par `get_ident()` de DRF, sans `NUM_PROXIES` : la clé est la chaîne `X-Forwarded-For` envoyée par le client, que nginx conserve (`$proxy_add_x_forwarded_for`). En changeant cet en-tête, l'attaquant obtient de nouvelles tentatives pendant le blocage. L'IP falsifiée est aussi écrite dans le journal d'audit. |
| **Preuve** | `codes : [400, 400, 400]` pendant que la même IP reçoit 429 (fichier JSON, test 20b). Déjà reproduit dans `docs/securite/INCIDENT_SCENARIO_4.3.md`, écart 3 (PR `feature/4.3-execution`). |
| **Menace STRIDE** | T01 (Spoofing — credential stuffing), T12 |
| **Cause exacte** | `NUM_PROXIES` n'est pas réglé dans `REST_FRAMEWORK` (`backend/config/settings/base.py`), et `infra/nginx/nginx.conf.template` (lignes 23 et 33) transmet `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`, qui ajoute l'IP réelle à la valeur envoyée par le client au lieu de la remplacer. |
| **Recommandation** | `NUM_PROXIES = 1` dans `REST_FRAMEWORK`, ou `proxy_set_header X-Forwarded-For $remote_addr;` dans nginx. La PR P1 de verrouillage par compte (commit `6e15015`, non fusionnée) atténue ce point. Le correctif de revue `fix/p2-securite-revue` (PR ouverte) **ne traite pas** ce point : il ne modifie ni nginx, ni les settings, ni `apps/auth`. |
| **Propriétaire proposé** | P4 (nginx, settings), P1 (`apps/auth`) |
| **Statut** | Ouvert |

### Vuln-02 : Rate limit de connexion réparti par worker gunicorn

| Champ | Valeur |
|-------|--------|
| **Sévérité** | Moyen |
| **Test #** | 20 |
| **Endpoint** | `POST /api/auth/connexion/` |
| **Description** | Le compteur est dans `LocMemCache`, propre à chacun des 2 workers : le 429 arrive entre la 6e et la 11e requête selon la répartition (7e ici, 9e lors du scénario 4.3), et un redémarrage remet le compteur à zéro. |
| **Preuve** | `codes : [400, 400, 400, 400, 400, 400, 429]` |
| **Menace STRIDE** | T01 |
| **Recommandation** | Cache partagé (Redis) pour le rate limiting. |
| **Propriétaire proposé** | P4 (`config/settings`, infra) |
| **Statut** | Ouvert |

### Vuln-03 : Dépôt de rapport impossible dans la stack `docker compose` (volume non inscriptible)

| Champ | Valeur |
|-------|--------|
| **Sévérité** | Moyen (disponibilité d'une fonction métier, EF-10) |
| **Test #** | Préparation du test 5 (hors plan) |
| **Endpoint** | `deposer_rapport` (utilisé par `POST /api/rapports/admin/commandes/{id}/`) |
| **Description** | Le volume `rapports_data` est monté sur `/app/stockage_rapports`, qui appartient à `root` (`drwxr-xr-x root root`), alors que le backend tourne en `appuser` (uid 1001). Toute écriture du rapport chiffré échoue. La transaction est bien annulée (pas de rapport orphelin), mais aucun rapport ne peut être livré. |
| **Preuve** | `PermissionError: [Errno 13] Permission denied: '/app/stockage_rapports/….enc'` |
| **Menace STRIDE** | — (Denial of Service par mauvaise configuration) |
| **Recommandation** | Créer `/app/stockage_rapports` dans le Dockerfile avant `chown -R appuser /app` (le volume hérite alors des droits), ou corriger les droits du volume existant. |
| **Propriétaire proposé** | P4 (Docker / infra), P3 (`apps/rapports`) |
| **Statut** | Ouvert |

### Vuln-04 : Message d'erreur Stripe renvoyé tel quel au client

| Champ | Valeur |
|-------|--------|
| **Sévérité** | Faible |
| **Test #** | 10, §5 |
| **Endpoint** | `POST /api/payments/create-payment-intent/` |
| **Description** | En cas d'erreur Stripe, la vue renvoie `{"detail": str(exc)}` en 503 : le message interne de Stripe (ici, l'absence de clé API) est exposé au client. |
| **Preuve** | `503 {"detail":"You did not provide an API key. You need to provide your API key in the Authorization header…"}` |
| **Menace STRIDE** | Information disclosure |
| **Recommandation** | Message générique au client, détail seulement dans les logs. |
| **Propriétaire proposé** | P2 (`apps/payments`) |
| **Statut** | Corrigé sur la branche `fix/p2-securite-revue` (commit `613efff`, poussé), en attente de fusion sur `main` |

### Vuln-05 : Messages 404 qui révèlent les noms de modèles

| Champ | Valeur |
|-------|--------|
| **Sévérité** | Info |
| **Test #** | 2, 3 |
| **Endpoint** | `GET /api/payments/recus/{id}/`, `POST /api/payments/create-payment-intent/` |
| **Description** | `get_object_or_404` renvoie le message par défaut `No Recu matches the given query.` / `No Commande matches the given query.`, alors que les autres modules répondent `Non trouvé.`. Pas de fuite d'existence (même réponse que la ressource existe ou non), mais un message incohérent. |
| **Menace STRIDE** | Information disclosure (mineure) |
| **Recommandation** | Lever `NotFound()` sans message, comme `Introuvable404Mixin`. |
| **Propriétaire proposé** | P2 (`apps/payments`) |
| **Statut** | Ouvert |

### Vuln-06 : `STRIPE_WEBHOOK_SECRET` (et les clés Stripe) non transmis au backend par `docker-compose.yml`

| Champ | Valeur |
|-------|--------|
| **Sévérité** | Info (configuration) |
| **Test #** | 16, 17, 10 |
| **Description** | La section `environment` du service `backend` ne transmet ni `STRIPE_SECRET_KEY` ni `STRIPE_WEBHOOK_SECRET` : en local, aucun paiement ni webhook réel n'est possible. Le webhook échoue fermé (test 16b : un événement signé avec un secret vide est refusé). |
| **Menace STRIDE** | T04 (le contrôle n'a pas pu être vérifié de bout en bout) |
| **Recommandation** | Ajouter `STRIPE_SECRET_KEY: ${STRIPE_SECRET_KEY:-}` et `STRIPE_WEBHOOK_SECRET: ${STRIPE_WEBHOOK_SECRET:-}` (clés de **test** Stripe dans `.env`), puis rejouer les tests 10, 16, 17 et §5. |
| **Propriétaire proposé** | P4 (`docker-compose.yml`), P2 pour rejouer |
| **Statut** | Ouvert |

### Vuln-07 : MFA non imposé à la connexion

| Champ | Valeur |
|-------|--------|
| **Sévérité** | Élevé |
| **Test #** | 23 |
| **Endpoint** | `POST /api/auth/connexion/` |
| **Description** | `LoginView` (`backend/apps/auth/views.py`, `post`, l. 76) renvoie directement `access` et `refresh` dès que le mot de passe est bon, sans regarder si l'utilisateur a un appareil TOTP confirmé. `MFAVerifyView` (`backend/apps/auth/mfa.py`, l. 131) ne fait que vérifier un code et répondre « Code TOTP valide. » : elle ne conditionne la délivrance d'aucun jeton. Le second facteur est donc facultatif côté client : un attaquant qui a le mot de passe obtient une session complète. |
| **Preuve** | Appareil TOTP confirmé pour `client-b@test.local`, connexion avec le seul mot de passe : `HTTP 200, clés ['access', 'refresh']` ; `GET /api/auth/moi/` avec ce jeton : `HTTP 200` (test 23, fichier JSON, jetons masqués). |
| **Menace STRIDE** | Usurpation (Spoofing) — T01, T02 |
| **Recommandation** | Quand un appareil TOTP confirmé existe, renvoyer un jeton intermédiaire `mfa_required` (courte durée, inutilisable sur l'API) et ne délivrer `access` / `refresh` qu'après `POST /api/auth/mfa/verifier/`. La PR P1 `feat/p1-mfa-verrouillage-supervision` (commit `6e15015`, non fusionnée) traite ce point. |
| **Propriétaire proposé** | P1 (`apps/auth`) |
| **Statut** | Ouvert (correctif P1 en attente de fusion) |

---

## 4. Actions correctives

| Vuln | Action | Responsable | Délai | Issue GitHub |
|------|--------|-------------|-------|--------------|
| Vuln-01 | `NUM_PROXIES = 1` ou écraser `X-Forwarded-For` dans nginx ; fusionner le verrouillage par compte | P4, P1 | Avant la démo 4.4 | À créer |
| Vuln-02 | Cache Redis partagé pour le rate limiting | P4 | Avant la démo 4.4 | À créer |
| Vuln-03 | Créer `/app/stockage_rapports` dans le Dockerfile avant le `chown` | P4, P3 | Avant la démo 4.4 | À créer |
| Vuln-04 | Corrigé sur la branche `fix/p2-securite-revue` (commit `613efff`, poussé), en attente de fusion sur `main` | P2 | Immédiat | PR à ouvrir |
| Vuln-05 | `NotFound()` générique dans `apps/payments` | P2 | Avec Vuln-04 | — |
| Vuln-06 | Transmettre les clés Stripe de test au backend, puis rejouer 10, 16, 17, §5 | P4, puis P2 | Avant la démo 4.4 | À créer |
| Vuln-07 | Jeton intermédiaire `mfa_required`, JWT délivrés seulement après `/api/auth/mfa/verifier/` : relire et fusionner la PR `feat/p1-mfa-verrouillage-supervision` (6e15015), puis rejouer le test 23 | P1 | Avant la démo 4.4 | PR existante |

---

## 5. Conclusion

Campagne réalisée le 2026-12-18 sur la stack locale. Les contrôles d'autorisation (BOLA, escalade de privilège,
falsification d'état et de montant) sont conformes. Les points bloquants sont l'authentification : le MFA n'est pas
imposé à la connexion (Vuln-07), et le rate limit de connexion est contournable par `X-Forwarded-For` et réparti par worker. Le dépôt de rapport est cassé dans la stack Docker, et la partie
Stripe n'a pas pu être testée de bout en bout faute de clés de test transmises au backend : les tests 5, 10, 16,
17 et §5 sont à rejouer une fois Vuln-03 et Vuln-06 corrigées (`python docs/securite/campagne-4.2/campagne_burp.py`).

**Prochaine étape :** ☒ 4.3 Scénario incident (fait, PR `feature/4.3-execution`) ☐ 4.4 Démonstration d'efficacité
