# Rapport de campagne Burp Suite — SecOnDemand (Tâche 4.2)

> **Version :** 2.1 (statuts revérifiés le 2026-12-19 au soir)
> **Version précédente :** 2.0 — Campagne 4.2 (2026-12-18) étendue au paiement Hyperswitch (2026-12-19)  
> **Dates des campagnes :** 2026-12-18 (23:30 UTC-7) ; paiement : 2026-12-19  
> **Testeur :** P2 (Imane Arrach)  
> **Environnement :** ☒ Local (`localhost:8080`, `docker compose`) ☐ Staging  
> **Version de l'appli :** commit `4086dc7` (`origin/main`) — le code backend est identique à `bfcc939`, version des images testées  
> **Méthode :** les 22 tests du plan (`BURP_PLAN_TEST.md`, routes corrigées) ont été **rejoués par script**
> (`docs/securite/campagne-4.2/campagne_burp.py`, équivalent Burp Repeater / Intruder), avec des contrôles en plus :
> 20b (contournement par `X-Forwarded-For`), 23 (MFA imposé à la connexion, ajouté à 23:41 après redémarrage du backend)
> et la checklist §5 (réponse de création de PaymentIntent).
> Résultats bruts : `docs/securite/campagne-4.2/resultats-2026-12-18.json` (aucun jeton ni secret).

> **Extension paiement (2026-12-19) :** après le passage de Stripe à Hyperswitch (TP2, PR 86 à 90), la section 3
> du plan a été réécrite et rejouée par `docs/securite/campagne-paiement/campagne_paiement.py` sur
> `localhost:8088`, Hyperswitch local en mode test (processeurs fictifs, cartes de test) : **34 contrôles, 34 conformes**.
> Le test 44 (script injecté, CSP) a été fait dans un navigateur. Les tests d'authentification (20, 20b, 23) n'ont
> pas été rejoués ce jour : leurs résultats du 2026-12-18 restent valables tant que les correctifs P1/P4 ne sont pas fusionnés.
> Résultats bruts : `docs/securite/campagne-paiement/resultats-2026-12-19.json` (aucun jeton, `client_secret` ni clé).

- [x] **Captures Burp du paiement** (2026-12-19, requêtes du script passées par le proxy Burp, port 8090 car Hyperswitch occupe 8080) :
  `docs/securite/campagne-paiement/captures/` : test 16 (corps modifié, 400), test 30 (faux webhook signé, `ignored`),
  test 41 (deux remboursements simultanés : 201 et 409), test 45 (4 essais de carte, blocage `IR_16`).
  Les jetons JWT et `client_secret` des requêtes ne figurent sur aucune capture.
- [x] **Captures Burp Repeater et Intruder** (2026-12-20, stack locale, après la PR 48) : tests 1, 3, 11 et 15
  (Repeater, section 2.1), test 20 (Intruder) et 20b (Repeater), section 2.6. Les jetons JWT de test sont masqués.

---

## 1. Résumé exécutif

| Catégorie | Critique | Élevé | Moyen | Faible | Info |
|-----------|:--------:|:-----:|:-----:|:------:|:----:|
| Autorisation | | | | | 1 |
| Paiement | | | | | 2 |
| Authentification | | 2 | 1 | | |
| Exploitation (hors plan) | | | 1 | | |
| **Total** | 0 | 2 | 2 | 0 | 3 |

Vulnérabilités ouvertes au 2026-12-19 : Vuln-04 est corrigée sur `main` et Vuln-06 n'a plus d'objet (Stripe retiré) ;
Vuln-08 est ajoutée (Info).

Sur les 22 tests du plan : **17 conformes, 1 non conforme (test 20), 4 non exécutables (5, 10, 16, 17)**.
Contrôles en plus : 20b et 23 non conformes, 16b conforme, §5 non exécutable.

Paiement Hyperswitch (2026-12-19) : **34 contrôles conformes sur 34**, dont les 4 tests non exécutables du 2026-12-18
côté paiement (10, 16, 17, §5), désormais rejoués de bout en bout.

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

Captures Burp Repeater du 2026-12-20 (jetons masqués) :

| Test 1 : la commande d'un autre client répond 404 | Test 3 : payer la commande d'un autre client répond 404 |
| --- | --- |
| ![Test 1](captures/burp-test-01.png) | ![Test 3](captures/burp-test-03.png) |
| **Test 11 : le montant envoyé par le client est refusé (400)** | **Test 15 : un faux webhook est refusé (400)** |
| ![Test 11](captures/burp-test-11.png) | ![Test 15](captures/burp-test-15.png) |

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
| 10 | `amount: 1` et `currency: USD` dans la création du paiement (rejoué le 2026-12-19, Hyperswitch) | 201 ; chez Hyperswitch : `amount 650000`, `currency MAD` (test 10b) | ☒ Oui ☐ Non | Le 2026-12-18 : non exécutable (Stripe non configuré, Vuln-04) |
| 11 | `montant_centimes: 1` dans `POST /api/commandes/` | 400 `{"montant_centimes":["Champ non autorisé."]}` | ☒ Oui ☐ Non | Champ refusé (StrictFieldsMixin) |

### 2.4 Falsification d'état

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 12 | `PATCH /api/commandes/{A}/` `{"etat":"payee"}` | 405 | ☒ Oui ☐ Non | |
| 13 | `PUT /api/commandes/{A}/` `{"etat":"livree", …}` | 405 | ☒ Oui ☐ Non | |

### 2.5 Paiement Hyperswitch (rejoué le 2026-12-19)

Les anciens tests 14 à 17 (webhook Stripe) sont remplacés par leurs équivalents Hyperswitch. Plan : section 3 de
`BURP_PLAN_TEST.md` v2.0.

**Création et parcours**

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| §5 | Clés de la réponse de `create-payment-intent` | `['client_secret', 'payment_id']` | ☒ Oui ☐ Non | Ni montant ni donnée de carte |
| 3b | `create-payment-intent` sur la commande d'un autre client | 404 `No Commande matches the given query.` | ☒ Oui ☐ Non | Message par défaut toujours présent (Vuln-05) |
| 24 | Commande déjà payée | 400 `Cette commande ne peut pas être payée.` | ☒ Oui ☐ Non | |
| 25 | Sans jeton | 401 | ☒ Oui ☐ Non | |
| 26 | `commande_id` = `../../admin` | 400 `Doit être un UUID valide.` | ☒ Oui ☐ Non | |
| 27 | Carte 4242… confirmée chez Hyperswitch (clé publique + `client_secret`, comme le SDK) | `succeeded` via `stripe_test`, commande `payee` après le webhook, reçu émis | ☒ Oui ☐ Non | Livraison seulement après le webhook (PR 90) |
| 28 | Carte 4000 0000 0000 0002 | `failed`, commande `en_attente_paiement` | ☒ Oui ☐ Non | |
| §5b | Numéro de carte dans le journal du backend | Absent | ☒ Oui ☐ Non | SAQ A : la carte ne va qu'à 8080/9050 |

**Webhook HMAC-SHA512**

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 14 | Sans `X-Webhook-Signature-512` | 400 `Signature invalide.` | ☒ Oui ☐ Non | |
| 15 / 15b | Signature `00` / signé avec une autre clé | 400 / 400 | ☒ Oui ☐ Non | |
| 16 | Signature valide d'un autre corps | 400 | ☒ Oui ☐ Non | Le 2026-12-18 : non exécutable (Vuln-06) |
| 17 | Même événement signé deux fois | `ok` puis `already_processed` | ☒ Oui ☐ Non | Idem |
| 29 | `payment_succeeded` signé avec la vraie clé, `payment_id` inconnu | 503 `Vérification du paiement impossible.` ; commande en attente | ☒ Oui ☐ Non | Voir observation O-1 |
| 30 | `payment_succeeded` signé avec la vraie clé, vrai paiement non confirmé d'une autre commande | 200 `{"status":"ignored"}` ; commande en attente, aucun reçu | ☒ Oui ☐ Non | La relecture par l'API fait foi (TP2 Q31) |
| 31 | `payment_id` = `../refunds` | 503, aucun appel hors `/payments/{id}` | ☒ Oui ☐ Non | Liste blanche `[A-Za-z0-9_-]` |
| 32 | Corps tronqué correctement signé | 400 `Payload invalide.` | ☒ Oui ☐ Non | |
| 33 | `refund_failed` signé, `refund_id` inconnu | 200 `ok`, aucun effet | ☒ Oui ☐ Non | Vuln-08 |

**Remboursement administrateur**

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 34 | Jeton du client propriétaire | 403 | ☒ Oui ☐ Non | |
| 35 | Sans jeton | 401 | ☒ Oui ☐ Non | |
| 36 | UUID inconnu (admin) | 404 `Non trouvé.` | ☒ Oui ☐ Non | |
| 37 | Commande non payée | 409 `Cette commande n'a pas été payée.` | ☒ Oui ☐ Non | |
| 38 / 38b | Motif de 1 / 300 caractères | 400 / 400 | ☒ Oui ☐ Non | |
| 39 | Commande payée | 201, statut `reussi`, 650000 MAD | ☒ Oui ☐ Non | |
| 40 | Deuxième demande | 409 `Cette commande a déjà été remboursée.` | ☒ Oui ☐ Non | |
| 41 | Deux demandes simultanées | `[201, 409]`, un seul remboursement en base | ☒ Oui ☐ Non | Verrou `select_for_update` + OneToOne |
| 42 | Journal d'audit | Succès et refus tracés (`remboursement`) | ☒ Oui ☐ Non | |

**CSP et test de cartes**

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 43 | En-tête CSP de `GET /` | `script-src 'self' http://localhost:9050`, `frame-src http://localhost:9050`, `object-src 'none'`, `frame-ancestors 'none'` | ☒ Oui ☐ Non | `style-src 'unsafe-inline'` relevé aussi par ZAP (`ZAP_RESULTATS.md`) |
| 44 | Navigateur : script `cdn.jsdelivr.net`, script en ligne, `fetch`, image, iframe vers `example.com` | 5 violations `securitypolicyviolation`, tout bloqué | ☒ Oui ☐ Non | |
| 45 | 4 essais de la carte refusée depuis la même IP | `200 failed`, `200 failed`, `400 IR_16`, `400 IR_16` | ☒ Oui ☐ Non | Blocage au 3e essai (`card_ip_blocking_threshold = 3`) |

**Observation O-1 (sans gravité) :** un faux `payment_succeeded` dont le `payment_id` est inconnu de Hyperswitch reçoit
503 (Hyperswitch répond 404 à la relecture, traitée comme une panne) et non `{"status":"ignored"}` comme l'indique
`PAIEMENT_HYPERSWITCH.md` §6. Aucune livraison n'a lieu et l'événement n'est pas enregistré. Seul effet : un vrai
webhook mal formé de ce type serait renvoyé par Hyperswitch au lieu d'être écarté. Correction possible (P2) :
distinguer 404 des autres erreurs dans `hyperswitch_client` et répondre `ignored`. **Corrigé** dans
`fix/p2-paiement-revue-dast` (`ObjetInconnu`) : le test 29 et le test 31 répondent désormais `{"status":"ignored"}`.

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

**Rejeu du 2026-12-20 (après la PR 48)**, stack locale, cache vidé avant le test 20 :

| N° | Résultat | Conforme | Note |
|----|----------|----------|------|
| 20 | `[400, 400, 400, 400, 400, 429, 429, 429]` : 429 à la **6e** | ☒ Oui ☐ Non | Compteur partagé entre workers : la limite de 5 essais par 15 min est exacte (Vuln-02 corrigée) |
| 20b | `[429, 429, 429]` avec `X-Forwarded-For` 203.0.113.1/.2/.3 | ☒ Oui ☐ Non | L'en-tête ne permet plus de contourner la limite (Vuln-01 corrigée) |
| 23 | Connexion de `client-b` (TOTP confirmé) par mot de passe seul : 200 avec seulement `mfa_requis` et `mfa_jeton`, aucun `access` ni `refresh` | ☒ Oui ☐ Non | Les jetons ne sont délivrés qu'après le code TOTP (Vuln-07 corrigée) |

Lors du rejeu complet de la campagne le même soir, le script a noté le test 20 « non conforme » (429 à la 5e
tentative de la boucle) : c'est un faux négatif du script, car la connexion du test 23, jouée juste avant, avait
déjà consommé un essai sur la même adresse IP. Le rejeu isolé ci-dessus, cache vidé, donne bien le 429 à la 6e.

**Test 20 dans Burp Intruder** : la requête 0 est la requête d'origine, puis 4 mauvais mots de passe donnent 400.
La 6e tentative (`faux5`) reçoit `429 Too Many Requests` avec `Retry-After`.

![Test 20 : Intruder, 429 à la 6e tentative](captures/burp-test-20.png)

**Test 20b dans Burp Repeater** : pendant le blocage, la même connexion avec `X-Forwarded-For: 203.0.113.3`
reçoit toujours 429. Changer l'en-tête ne remet plus le compteur à zéro.

![Test 20b : X-Forwarded-For ne contourne plus la limite](captures/burp-test-20b.png)

### 2.7 Checklist finale (§5 du plan)

| Point | Résultat |
|-------|----------|
| Tests BOLA → 404 (et pas 403) | ☒ Oui (tests 1 à 4) ; test 5 non exécutable |
| Aucun endpoint admin accessible avec un jeton client | ☒ Oui (tests 6 à 9) |
| Webhook : signatures invalides rejetées | ☒ Oui (14, 15, 15b, 16, 17, 2026-12-19) ; un webhook signé n'est cru qu'après relecture par l'API (29, 30) |
| Rate limiting actif sur `/api/auth/connexion/` | ☐ Partiel : actif mais contournable et réparti par worker |
| Montants calculés côté serveur | ☒ Oui (11 ; 10 et 10b chez Hyperswitch le 2026-12-19) |
| Seul `client_secret` transmis (pas de donnée de carte) | ☒ Oui : `client_secret` et `payment_id` (§5), numéro de carte absent du journal (§5b) |
| Remboursement : admin seulement, un par commande | ☒ Oui (34 à 42, y compris en parallèle) |
| CSP : script ou iframe d'un autre domaine bloqué | ☒ Oui (43, 44) |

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
| **Statut** | Corrigé dans le code (PR 48, fusionnée) : `NUM_PROXIES = 1` dans `REST_FRAMEWORK` et verrouillage par compte. Confirmé par le test 20b, rejoué le 2026-12-20. |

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
| **Statut** | Corrigé dans le code (PR 48, fusionnée) : cache partagé en base (`DatabaseCache`). Confirmé par le test 20, rejoué le 2026-12-20. |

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
| **Statut** | Corrigé sur le staging le 2026-12-20 : dossier inscriptible (confirmé par P4). |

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
| **Statut** | Corrigé sur `main` : la vue Hyperswitch renvoie « Le service de paiement est indisponible. » et ne journalise que le détail (2026-12-19) |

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
| **Statut** | Corrigé dans `fix/p2-paiement-revue-dast` : `objet_ou_404` et `Introuvable404Mixin` répondent `Non trouvé.` (tests unitaires ajoutés) |

### Vuln-06 : `STRIPE_WEBHOOK_SECRET` (et les clés Stripe) non transmis au backend par `docker-compose.yml`

| Champ | Valeur |
|-------|--------|
| **Sévérité** | Info (configuration) |
| **Test #** | 16, 17, 10 |
| **Description** | La section `environment` du service `backend` ne transmet ni `STRIPE_SECRET_KEY` ni `STRIPE_WEBHOOK_SECRET` : en local, aucun paiement ni webhook réel n'est possible. Le webhook échoue fermé (test 16b : un événement signé avec un secret vide est refusé). |
| **Menace STRIDE** | T04 (le contrôle n'a pas pu être vérifié de bout en bout) |
| **Recommandation** | Ajouter `STRIPE_SECRET_KEY: ${STRIPE_SECRET_KEY:-}` et `STRIPE_WEBHOOK_SECRET: ${STRIPE_WEBHOOK_SECRET:-}` (clés de **test** Stripe dans `.env`), puis rejouer les tests 10, 16, 17 et §5. |
| **Propriétaire proposé** | P4 (`docker-compose.yml`), P2 pour rejouer |
| **Statut** | Sans objet depuis le passage à Hyperswitch : les clés `HYPERSWITCH_*` sont transmises au backend et les tests 10, 16, 17 et §5 ont été rejoués le 2026-12-19 |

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
| **Statut** | Corrigé dans le code (PR 48, fusionnée) : les jetons ne sont délivrés qu'après le code TOTP. Confirmé par le test 23, rejoué le 2026-12-20. |

### Vuln-08 : Webhooks de remboursement crus sur la seule signature

| Champ | Valeur |
|-------|--------|
| **Sévérité** | Info |
| **Test #** | 33 |
| **Endpoint** | `POST /api/payments/webhook/` (événements `refund_*`) |
| **Description** | Pour `payment_succeeded`, le backend relit le paiement auprès de Hyperswitch avant d'agir. Pour `refund_*`, `maj_remboursement_depuis_webhook` met à jour le statut du remboursement à partir du corps du webhook, sans relecture. Avec la clé de signature volée, un attaquant peut faire passer un remboursement réussi à « échec » dans SecOnDemand, ce qui rouvre la possibilité d'une nouvelle demande (Hyperswitch refuserait toutefois un second remboursement au-delà du montant payé). |
| **Preuve** | Test 33 : `refund_failed` signé accepté (200 `ok`) ; lecture de `apps/payments/services.py`, `maj_remboursement_depuis_webhook`. |
| **Menace STRIDE** | Tampering — T19, T22 (suppose la clé de signature compromise, T21) |
| **Recommandation** | Relire le remboursement par `GET /refunds/{refund_id}` avant de changer son statut, comme pour les paiements. |
| **Propriétaire proposé** | P2 (`apps/payments`) |
| **Statut** | Corrigé dans `fix/p2-paiement-revue-dast` : `maj_remboursement_depuis_webhook` relit le remboursement par `GET /refunds/{id}` (503 si l'API est injoignable, événement non enregistré) |

---

## 4. Actions correctives

| Vuln | Action | Responsable | Délai | Issue GitHub |
|------|--------|-------------|-------|--------------|
| Vuln-01 | `NUM_PROXIES = 1` et verrouillage par compte | P4, P1 | Corrigé (PR 48) ; test 20b rejoué le 2026-12-20 | PR 48 |
| Vuln-02 | Cache partagé pour le rate limiting (`DatabaseCache`) | P4 | Corrigé (PR 48) ; test 20 rejoué le 2026-12-20 | PR 48 |
| Vuln-03 | Créer `/app/stockage_rapports` dans le Dockerfile avant le `chown` | P4, P3 | Corrigé sur le staging (2026-12-20) | P4 |
| Vuln-04 | Corrigé sur `main` (message générique, détail dans le journal) | P2 | Fait | — |
| Vuln-05 | `NotFound()` générique dans `apps/payments` | P2 | Fait (PR 94) | — |
| Vuln-06 | Sans objet (Hyperswitch) ; 10, 16, 17, §5 rejoués le 2026-12-19 | — | Fait | — |
| Vuln-08 | Relire le remboursement par l'API avant de changer son statut | P2 | Fait (PR 94) | — |
| Vuln-07 | Jeton intermédiaire `mfa_required`, JWT délivrés seulement après `/api/auth/mfa/verifier/` : fusionné (PR 48) ; test 23 rejoué le 2026-12-20 | P1 | Corrigé | PR 48 |

---

## 5. Conclusion

Campagne réalisée le 2026-12-18 sur la stack locale. Les contrôles d'autorisation (BOLA, escalade de privilège,
falsification d'état et de montant) sont conformes. Les points bloquants sont l'authentification : le MFA n'est pas
imposé à la connexion (Vuln-07), et le rate limit de connexion est contournable par `X-Forwarded-For` et réparti par worker. Le dépôt de rapport est cassé dans la stack Docker, et la partie
Stripe n'a pas pu être testée de bout en bout faute de clés de test transmises au backend : les tests 5, 10, 16,
17 et §5 sont à rejouer une fois Vuln-03 et Vuln-06 corrigées (`python docs/securite/campagne-4.2/campagne_burp.py`).

Extension paiement du 2026-12-19 : le paiement Hyperswitch tient sur tous les points testés (montant, webhook signé
et relu par l'API, rejeu, remboursement unique même en parallèle, CSP, blocage du test de cartes). Restent deux
points d'information côté paiement (Vuln-05, Vuln-08), à traiter par P2.

**Prochaine étape :** ☒ 4.3 Scénario incident (fait, PR `feature/4.3-execution`) ☐ 4.4 Démonstration d'efficacité

Mise à jour du 2026-12-19 au soir : les trois failles d'authentification (Vuln-01, 02 et 07) sont corrigées dans
le code par la PR 48, fusionnée sur `main`. Les tests 20, 20b et 23, rejoués le 2026-12-20, le confirment.
Vuln-03 est toujours ouverte. Vuln-05 et Vuln-08 sont corrigées (PR 94). En refaisant un paiement complet dans le
navigateur, j'ai trouvé un nouveau point, R-1 : un paiement fait avec le formulaire du SDK ne peut pas être
remboursé, car le type de carte n'est pas enregistré (`Missing required param: payment_method_type`). La
campagne ne l'avait pas vu car le script confirmait les paiements par l'API. Cause : table des BIN vide dans
Hyperswitch auto-hébergé ; corrigé par `campagne-paiement/cartes_test_bin.sql` (PR 104). Détail dans
`RAPPORT_P2.md`, §3.3.
