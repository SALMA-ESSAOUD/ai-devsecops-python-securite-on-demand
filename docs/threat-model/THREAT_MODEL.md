# Modèle de menaces SecOnDemand — STRIDE v0.1

## 1. Périmètre et acteurs

### Périmètre

Le périmètre couvre l'ensemble de la plateforme SecOnDemand dans sa version actuelle et planifiée :

- **Backend Django 5.2 / DRF** : API REST, authentification JWT, webhooks Stripe, module paiements.
- **Frontend React** : interface utilisateur web (répertoire `web/`).
- **Base de données PostgreSQL 17** : stockage persistant des utilisateurs, commandes et événements.
- **Stripe (mode test)** : processeur de paiement externe, communication par webhooks signés HMAC-SHA256.
- **Navigateur client / application mobile (future)** : point d'entrée utilisateur.
- **Pipeline CI/CD GitHub Actions** : lint, tests, build Docker.

Sont exclus du périmètre : l'infrastructure physique, les systèmes internes de Stripe, et l'application mobile (hors périmètre tâche 1.5).

### Acteurs

| Acteur               | Description                                                                 |
|----------------------|-----------------------------------------------------------------------------|
| Client authentifié   | Utilisateur ayant un compte valide, accès aux endpoints `/api/orders/` etc. |
| Administrateur       | Utilisateur avec rôle admin, accès aux endpoints d'administration DRF.      |
| Attaquant externe    | Tiers non autorisé tentant d'exploiter des vulnérabilités réseau ou API.    |
| Stripe               | Service tiers envoyant des webhooks signés vers `/api/payments/webhook/`.   |
| Développeur / CI/CD  | Contributeur déclenchant les workflows GitHub Actions (lint, tests, build). |

---

## 2. Flux de données (DFD textuel)

Les flux de données suivants traversent le périmètre de l'application :

1. **Navigateur → nginx (HTTPS) → Backend Django** : le client envoie des requêtes HTTPS. nginx termine le TLS et relaie vers Gunicorn/Django. L'authentification est assurée par token JWT (Authorization: Bearer).

2. **Backend → PostgreSQL** : les requêtes ORM Django transitent sur le réseau Docker interne (`backend_net`). PostgreSQL n'est pas exposé à l'hôte ; aucun port n'est publié en dehors du réseau Docker.

3. **Stripe → Backend (webhook)** : Stripe envoie une requête HTTP POST vers l'endpoint webhook. La signature HMAC-SHA256 est vérifiée côté backend avant tout traitement (`stripe.Webhook.construct_event`, tolérance 300 s). L'idempotence est garantie par `ProcessedStripeEvent`.

4. **Backend → Stripe API (HTTPS)** : le backend appelle l'API Stripe via HTTPS pour créer des `PaymentIntent`. La clé secrète Stripe est lue depuis la variable d'environnement `STRIPE_SECRET_KEY`, jamais codée en dur.

5. **CI/CD → GitHub Actions** : les push et pull requests déclenchent lint (ruff), tests (pytest + PostgreSQL), build Docker, et SCA (pip-audit, npm audit, Syft SBOM). Les actions tierces sont épinglées par SHA 40 caractères pour prévenir les attaques sur la chaîne d'approvisionnement.

---

## 3. Inventaire des menaces (STRIDE)

| ID  | Catégorie STRIDE        | Composant                        | Description                                                                                                                                              | Contre-mesure                                                                                      | Statut   |
|-----|-------------------------|----------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------|----------|
| T01 | Usurpation d'identité   | Endpoint `/api/auth/login/`      | Bourrage d'identifiants (credential stuffing) : l'attaquant essaie des milliers de paires email/mdp.                                                    | Argon2 · rate-limiting 5 tentatives/15 min (`LoginRateThrottle`) · MFA TOTP (prévu)                | Partiel  |
| T02 | Usurpation d'identité   | Token JWT                        | Vol de token d'accès JWT par XSS ou interception réseau.                                                                                                 | Durée de vie 15 min · rotation des refresh tokens · blacklist après rotation                       | Couvert  |
| T03 | Falsification           | Token JWT                        | Falsification du contenu JWT (user_id, rôle) si `SECRET_KEY` est compromise.                                                                             | `SECRET_KEY` depuis env, erreur explicite si absente en production · algorithme HS256               | Couvert  |
| T04 | Falsification           | Webhook Stripe                   | Rejeu ou falsification d'un webhook Stripe (replay attack).                                                                                              | `ProcessedStripeEvent` unique par `event_id` · vérification HMAC-SHA256 (tolérance 300 s)          | Couvert  |
| T05 | Falsification           | API Commande (serializer)        | Falsification du champ `status` d'une commande via le serializer (famille T09/T17).                                                                      | Champ `status` en lecture seule dans tous les serializers DRF                                      | Partiel  |
| T06 | Répudiation             | Journal d'audit                  | Absence de trace immuable sur les actions sensibles (création commande, paiement).                                                                       | Module audit (prévu tâche 2.x) · logs structurés immuables                                         | Planifié |
| T07 | Divulgation             | Journal d'audit                  | Exposition de données sensibles (mot de passe, token, données carte) dans les logs ou l'audit.                                                           | Gestionnaire d'exceptions sécurisé · jamais de sérialisation de champs sensibles                   | Couvert  |
| T08 | Divulgation             | API DRF                          | Fuite d'informations techniques (stack trace, `DEBUG=True`) dans les réponses d'erreur.                                                                  | `DEBUG=False` par défaut en production · `secure_exception_handler` masque les détails             | Couvert  |
| T09 | Falsification           | API Commande (serializer)        | Falsification de `status` ou `amount_cents` via le serializer — ces champs sont en lecture seule dans tous les serializers.                              | Champs `read_only` dans les serializers DRF, validation côté modèle                                | Planifié |
| T10 | Élévation de privilège  | Vues DRF                         | Escalade de privilège : un client accède à des endpoints réservés aux administrateurs.                                                                   | `IsAuthenticated` par défaut · `IsAdminUser` sur endpoints admin · rôles explicites                | Couvert  |
| T11 | Élévation de privilège  | Querysets DRF                    | Accès aux objets d'un autre client (BOLA) : un client lit ou modifie les commandes d'un autre utilisateur.                                               | Querysets filtrés par `owner=request.user` · UUID non devinable                                    | Couvert  |
| T12 | Déni de service         | Endpoint `/api/auth/login/`      | Flood de requêtes d'authentification saturant la base ou le cache.                                                                                       | `AnonRateThrottle` 100/jour · `LoginRateThrottle` 5/15 min                                         | Couvert  |
| T13 | Déni de service         | Webhook Stripe                   | Flood de webhooks invalides saturant le traitement.                                                                                                      | Vérification de signature avant tout traitement · `continue-on-error` dans le workflow SCA        | Partiel  |
| T14 | Usurpation d'identité   | Session / refresh token          | Fixation de session : l'attaquant impose un token de session avant l'authentification.                                                                   | Rotation des refresh tokens à chaque login · blacklist après rotation                              | Couvert  |
| T15 | Divulgation             | Base de données PostgreSQL       | Accès direct à la base depuis l'extérieur du réseau Docker.                                                                                              | PostgreSQL sans port exposé à l'hôte · réseau Docker isolé `backend_net`                           | Couvert  |
| T16 | Falsification           | Pipeline CI/CD                   | Compromission du workflow CI via une action GitHub dont le tag est muté (supply-chain attack).                                                           | Actions épinglées par SHA 40 caractères · `CODEOWNERS` obligatoire                                 | Couvert  |
| T17 | Falsification           | API Commande (serializer)        | Falsification de `price_override` ou `discount_code` via le serializer — champ calculé côté serveur, non modifiable par le client.                       | Champs exclus du serializer client, recalcul serveur                                               | Planifié |

---

## 4. Hypothèses et exclusions

### Hypothèses

- TLS est terminé au niveau nginx ; le trafic interne Docker (`backend_net`) est considéré comme de confiance.
- Les clés Stripe (`STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`) sont stockées dans des variables d'environnement sécurisées, jamais dans le code source.
- Le serveur hébergeant Docker est géré et durci par l'infrastructure (hors périmètre applicatif).
- GitHub Actions est utilisé comme seule plateforme CI/CD.

### Exclusions

- Attaques physiques contre l'infrastructure (accès aux serveurs, disques, etc.).
- Compromission de l'infrastructure de Stripe elle-même.
- Module `orders/` : non implémenté, les menaces associées (T05, T09, T17) sont marquées *Planifié*.
- Module `audit/` : non implémenté, la menace T06 est marquée *Planifié*.
- Application mobile : hors périmètre tâche 1.5.
- Vulnérabilités dans les dépendances tierces : signalées par pip-audit/npm audit (workflow `sca.yml`), traitées au cas par cas.

---

## 5. Révisions

| Date       | Version | Auteur | Changement          |
|------------|---------|--------|---------------------|
| 2026-11-30 | 0.1     | P2     | Création initiale   |
