# Modèle de menaces SecOnDemand — STRIDE v0.9

## 1. Périmètre et acteurs

### Périmètre

Le périmètre couvre l'ensemble de la plateforme SecOnDemand dans sa version actuelle et planifiée :

- **Backend Django 5.2 / DRF** : API REST, authentification JWT, module paiements et webhooks Hyperswitch.
- **Frontend React** : interface utilisateur web (répertoire `web/`).
- **Base de données PostgreSQL 17** : stockage persistant des utilisateurs, commandes et événements.
- **Hyperswitch (installation locale, mode test)** : orchestrateur de paiement open source (TP2). Il reçoit les paiements par son SDK web, les achemine vers des processeurs fictifs (`paypal_test`, `stripe_test`) et notifie le backend par webhooks signés HMAC-SHA512.
- **Navigateur client** : point d'entrée utilisateur.
- **Application mobile Expo / React Native** (`mobile/`, reprise le 2026-12-22) : client de la même API. Le paiement s'y fait dans le navigateur sécurisé du téléphone, sur une page de notre site.
- **Pipeline CI/CD GitHub Actions** : lint, tests, build Docker.

Sont exclus du périmètre : l'infrastructure physique, les processeurs de paiement derrière Hyperswitch, le coffre de cartes de Hyperswitch. Les menaces propres à la connexion, au stockage des jetons et au binaire de l'app sont traitées par P1 et P4 dans `docs/securite/OWASP_MOBILE.md` ; ce modèle couvre le paiement et les reçus sur mobile (T28 à T32).

### Acteurs

| Acteur               | Description                                                                 |
|----------------------|-----------------------------------------------------------------------------|
| Client authentifié   | Utilisateur ayant un compte valide, accès aux endpoints `/api/orders/` etc. |
| Administrateur       | Utilisateur avec rôle admin, accès aux endpoints d'administration DRF.      |
| Attaquant externe    | Tiers non autorisé tentant d'exploiter des vulnérabilités réseau ou API.    |
| Hyperswitch          | Orchestrateur de paiement : API sur 8080, SDK web sur 9050, Control Center sur 9000. Envoie des webhooks signés vers `/api/payments/webhook/`. |
| Développeur / CI/CD  | Contributeur déclenchant les workflows GitHub Actions (lint, tests, build). |

---

## 2. Flux de données (DFD textuel)

La version graphique est dans `secondemand-threat-dragon.json`. Elle s'ouvre avec OWASP Threat Dragon 2
(<https://www.threatdragon.com>, « Open an existing threat model »).

Les flux de données suivants traversent le périmètre de l'application :

1. **Navigateur → nginx (HTTPS) → Backend Django** : le client envoie des requêtes HTTPS. nginx termine le TLS et relaie vers Gunicorn/Django. L'authentification est assurée par token JWT (Authorization: Bearer).

2. **Backend → PostgreSQL** : les requêtes ORM Django transitent sur le réseau Docker interne (`backend_net`). PostgreSQL n'est pas exposé à l'hôte ; aucun port n'est publié en dehors du réseau Docker.

3. **Hyperswitch → Backend (webhook)** : Hyperswitch envoie une requête HTTP POST vers l'endpoint webhook, sur le réseau Docker `hyperswitch_router_net`. La signature HMAC-SHA512 du corps brut (en-tête `X-Webhook-Signature-512`, clé « Payment Response Hash Key » du profil) est vérifiée en temps constant avant tout traitement ; sans clé configurée, tout webhook est refusé. La signature n'a pas d'horodatage : l'anti-rejeu repose sur `ProcessedPaymentEvent` (unique par `event_id`). Pour un paiement réussi, le backend relit ensuite le paiement par l'API (statut, montant, devise, commande) avant de marquer la commande payée.

4. **Backend → API Hyperswitch** : le backend crée les paiements (`POST /payments`), les relit (`GET /payments/{id}`) et rembourse (`POST /refunds`, administrateur seulement). La clé secrète est lue depuis `HYPERSWITCH_API_KEY` et envoyée dans l'en-tête `api-key`, jamais au navigateur ni dans les journaux.

4 bis. **Navigateur → SDK Hyperswitch** : la page de paiement charge `HyperLoader.js` depuis le SDK local (9050). Les champs de carte sont dans une iframe de cette origine : le numéro de carte va directement à Hyperswitch et ne passe jamais par nos serveurs (périmètre PCI DSS réduit, SAQ A). Le navigateur ne reçoit que la clé publique (`pk_…`) et le `client_secret` du paiement. Une Content-Security-Policy limite les scripts, iframes et connexions de la page à notre site, au SDK et à l'API Hyperswitch.

4 ter. **Application mobile → navigateur du téléphone → SDK Hyperswitch** : l'app crée le paiement avec son jeton (`POST /api/payments/create-payment-intent/`), puis ouvre `/paiement-mobile/<commande>` dans le navigateur sécurisé du système (Custom Tab Android, ASWebAuthenticationSession iOS). Le `client_secret` voyage dans le fragment de l'URL (`#cs=…`), qui n'est jamais envoyé au serveur ; la page l'efface de la barre d'adresse dès sa lecture. Les champs de carte sont ceux de l'iframe du SDK, sous la même CSP que le web. Après le paiement, la page renvoie vers l'adresse fixe `secondemand://paiement` ; l'app relit alors l'état de la commande auprès de l'API. Seul le webhook signé marque la commande payée.

5. **CI/CD → GitHub Actions** : les push et pull requests déclenchent lint (ruff), tests (pytest + PostgreSQL), build Docker, et SCA (pip-audit, npm audit, Syft SBOM). Les actions tierces sont épinglées par SHA 40 caractères pour prévenir les attaques sur la chaîne d'approvisionnement.

---

## 3. Inventaire des menaces (STRIDE)

| ID  | Catégorie STRIDE        | Composant                        | Description                                                                                                                                              | Contre-mesure                                                                                      | Statut   |
|-----|-------------------------|----------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------|----------|
| T01 | Usurpation d'identité   | Endpoint `/api/auth/login/`      | Bourrage d'identifiants (credential stuffing) : l'attaquant essaie des milliers de paires email/mdp.                                                    | Argon2 · rate-limiting 5 tentatives/15 min (`LoginRateThrottle`) · MFA TOTP · verrouillage après 5 échecs | Couvert  |
| T02 | Usurpation d'identité   | Token JWT                        | Vol de token d'accès JWT par XSS ou interception réseau.                                                                                                 | Durée de vie 15 min · rotation des refresh tokens · blacklist après rotation                       | Couvert  |
| T03 | Falsification           | Token JWT                        | Falsification du contenu JWT (user_id, rôle) si `SECRET_KEY` est compromise.                                                                             | `SECRET_KEY` depuis env, erreur explicite si absente en production · algorithme HS256               | Couvert  |
| T04 | Falsification           | Webhook de paiement              | Rejeu ou falsification d'un webhook Hyperswitch (replay attack, faux avis de paiement, TP2 Q30).                                                         | `ProcessedPaymentEvent` unique par `event_id` · HMAC-SHA512 en temps constant · refus si clé absente | Couvert  |
| T05 | Falsification           | API Commande (serializer)        | Falsification du champ `status` d'une commande via le serializer (famille T09/T17).                                                                      | Champ `status` en lecture seule dans tous les serializers DRF                                      | Couvert  |
| T06 | Répudiation             | Journal d'audit                  | Absence de trace immuable sur les actions sensibles (création commande, paiement).                                                                       | Journal d'audit en ajout seul (déclencheur PostgreSQL), lecture réservée aux administrateurs                                         | Couvert  |
| T07 | Divulgation             | Journal d'audit                  | Exposition de données sensibles (mot de passe, token, données carte) dans les logs ou l'audit.                                                           | Gestionnaire d'exceptions sécurisé · jamais de sérialisation de champs sensibles                   | Couvert  |
| T08 | Divulgation             | API DRF                          | Fuite d'informations techniques (stack trace, `DEBUG=True`) dans les réponses d'erreur.                                                                  | `DEBUG=False` par défaut en production · `secure_exception_handler` masque les détails             | Couvert  |
| T09 | Falsification           | API Commande (serializer)        | Falsification de `status` ou `amount_cents` via le serializer — ces champs sont en lecture seule dans tous les serializers.                              | Champs `read_only` dans les serializers DRF, validation côté modèle                                | Couvert  |
| T10 | Élévation de privilège  | Vues DRF                         | Escalade de privilège : un client accède à des endpoints réservés aux administrateurs.                                                                   | `IsAuthenticated` par défaut · `IsAdminUser` sur endpoints admin · rôles explicites                | Couvert  |
| T11 | Élévation de privilège  | Querysets DRF                    | Accès aux objets d'un autre client (BOLA) : un client lit ou modifie les commandes d'un autre utilisateur.                                               | Querysets filtrés par `owner=request.user` · UUID non devinable                                    | Couvert  |
| T12 | Déni de service         | Endpoint `/api/auth/login/`      | Flood de requêtes d'authentification saturant la base ou le cache.                                                                                       | `AnonRateThrottle` 100/jour · `LoginRateThrottle` 5/15 min                                         | Couvert  |
| T13 | Déni de service         | Webhook de paiement              | Flood de webhooks invalides saturant le traitement.                                                                                                      | Vérification de signature avant tout traitement (aucune lecture en base ni appel API, seule une ligne d'audit est écrite) · limite propre au webhook (300/min par IP)       | Couvert  |
| T14 | Usurpation d'identité   | Session / refresh token          | Fixation de session : l'attaquant impose un token de session avant l'authentification.                                                                   | Rotation des refresh tokens à chaque login · blacklist après rotation                              | Couvert  |
| T15 | Divulgation             | Base de données PostgreSQL       | Accès direct à la base depuis l'extérieur du réseau Docker.                                                                                              | PostgreSQL sans port exposé à l'hôte · réseau Docker isolé `backend_net`                           | Couvert  |
| T16 | Falsification           | Pipeline CI/CD                   | Compromission du workflow CI via une action GitHub dont le tag est muté (supply-chain attack).                                                           | Actions épinglées par SHA 40 caractères · `CODEOWNERS` obligatoire                                 | Couvert  |
| T17 | Falsification           | API Commande (serializer)        | Falsification de `price_override` ou `discount_code` via le serializer — champ calculé côté serveur, non modifiable par le client.                       | Champs exclus du serializer client, recalcul serveur                                               | Couvert  |
| T18 | Divulgation             | Page de paiement                 | Script malveillant injecté (bibliothèque tierce compromise) qui copie les données de carte saisies et les envoie à l'attaquant (TP2 partie 4).          | Champs de carte dans l'iframe du SDK (illisibles par la page) · CSP `script-src`/`connect-src`/`frame-src` restreints · aucune bibliothèque de paiement npm | Couvert  |
| T19 | Usurpation d'identité   | Webhook de paiement              | Faux webhook signé avec la Payment Response Hash Key volée : la commande serait livrée sans paiement (TP2 Q31).                                         | Relecture du paiement par l'API avant livraison : statut `succeeded`, montant, devise et `commande_id` doivent correspondre | Couvert  |
| T20 | Falsification           | Création du paiement             | Montant ou devise imposés par le client lors de la création du paiement.                                                                                 | Montant et devise lus dans la commande côté serveur · paramètres du client ignorés                 | Couvert  |
| T21 | Divulgation             | Clé API Hyperswitch              | Vol de la clé secrète : création de paiements, remboursements et lecture des données de paiement par l'attaquant.                                       | Clé seulement côté serveur (variable d'environnement) · jamais journalisée · rotation (ROTATION_SECRETS.md) · seule la clé publique dans le front | Couvert  |
| T22 | Élévation de privilège  | Remboursement                    | Remboursement par un non-administrateur, ou double remboursement d'une même commande (y compris par deux requêtes simultanées).                        | `EstAdministrateur` · verrou `SELECT … FOR UPDATE` · `Remboursement` OneToOne par commande (409) · journal d'audit succès et refus | Couvert  |
| T23 | Déni de service         | Paiement par carte               | Test de cartes volées par un robot : nombreux essais rapides de petits montants (TP2 partie 8).                                                         | `card_testing_guard_config` du profil Hyperswitch (blocage carte + IP après 3 essais) · anti-fraude par compte client (10 créations de paiement par heure, blocage 24 h après 5 refus, HTTP 429, journal d'audit et compteur Prometheus) · surveillance des échecs dans Analytics | Couvert   |
| T24 | Déni de service         | Processeur de paiement           | Panne d'un processeur ou de l'API Hyperswitch.                                                                                                           | Routage entre processeurs dans Hyperswitch (Control Center) · 503 au webhook pour être renvoyé · message neutre au client | Partiel  |
| T25 | Usurpation d'identité   | Compte administrateur SecOnDemand | Vol du mot de passe d'un administrateur (hameçonnage, réutilisation) : l'attaquant rembourse des commandes, change l'état des missions et lit tous les rapports. | Rôle admin jamais attribué par l'inscription (création en ligne de commande seulement) · journal d'audit des connexions et des remboursements · MFA TOTP disponible ; MFA demandée à la connexion et obligatoire pour le rôle admin (PR 48 de P1, fusionnée) | Couvert  |
| T26 | Usurpation d'identité   | Control Center Hyperswitch       | Vol d'un compte d'employé du tableau de bord de paiement (ou mot de passe démo par défaut laissé actif) : consultation des transactions, remboursements, routage, création de clés API. | Port 9000 fermé sur le staging (accès par tunnel SSH) · mot de passe démo à changer · SSO OpenID Connect avec MFA chez le fournisseur d'identité, politique « SSO seul » et invitation préalable obligatoire (`allow_signup: false`), démontrés au TP3 | Partiel  |
| T27 | Élévation de privilège  | Départ d'un employé              | Un employé parti garde l'accès : jeton ou session encore valides, compte oublié dans un des outils. | SecOnDemand : `is_active = False` refuse tout de suite le jeton d'accès (`JWTAuthentication`, `CHECK_USER_IS_ACTIVE`) et le refresh (`USER_AUTHENTICATION_RULE`) · Hyperswitch : désactivation chez le fournisseur d'identité (TP3) ; une session déjà ouverte dans le Control Center dure jusqu'à son expiration | Couvert  |
| T28 | Divulgation             | Lien de paiement mobile          | Le `client_secret` passé de l'app à la page de paiement fuit par l'URL : journaux nginx, en-tête Referer, historique du navigateur. | Secret dans le fragment (`#cs=`), jamais dans le chemin ni la requête · format vérifié avant de construire l'URL · effacé de l'adresse dès la lecture (`history.replaceState`) · jamais enregistré ni journalisé par l'app | Couvert  |
| T29 | Falsification           | Retour dans l'app (lien profond) | Une autre app ou une page ouvre `secondemand://paiement?commande=…` pour faire croire à un paiement réussi. | L'app ne lit rien dans le lien de retour : elle relit l'état de la commande auprès de l'API · seule la réception du webhook signé et relu (T04, T19) marque la commande payée | Couvert  |
| T30 | Usurpation d'identité   | App mobile → serveurs            | Hameçonnage ou fuite du jeton : l'app ouvrirait une page de paiement ou suivrait un lien « page suivante » fourni par une réponse, vers un autre serveur. | Page de paiement construite sur l'adresse HTTPS configurée seulement (`API_BASE_URL`) · identifiants vérifiés (UUID) · adresse de retour fixe (pas de redirection ouverte) · lien de pagination suivi seulement s'il pointe vers notre API | Couvert  |
| T31 | Divulgation             | Reçus dans l'app                 | Un client modifie l'app (ou rejoue ses requêtes) pour lire les reçus d'un autre client. | Aucun contrôle côté app : l'API filtre les reçus par propriétaire et répond 404 à l'identique pour un reçu d'autrui ou inexistant (T11) | Couvert  |
| T32 | Divulgation             | SDK web Hyperswitch (tiers)      | Constaté le 2026-12-24 : l'iframe du SDK (v0.135.0) charge un pixel de télémétrie `static.scarf.sh` dont l'en-tête Referer contient le `client_secret`. Un tiers apprend donc un secret qui permet de régler ce paiement et d'en lire l'état. Même SDK sur le web. | nginx devant le serveur du SDK (staging) : `sub_filter` qui retire l'adresse du pixel de la page · CSP `img-src` sans static.scarf.sh si une autre version le réintroduit · `Referrer-Policy: no-referrer`. Limite : la pile de développement locale sert le SDK sans nginx (secret de test seulement) | Couvert  |

---

## 4. Hypothèses et exclusions

### Hypothèses

- TLS est terminé au niveau nginx ; le trafic interne Docker (`backend_net`) est considéré comme de confiance.
- Les clés Hyperswitch (`HYPERSWITCH_API_KEY`, `HYPERSWITCH_WEBHOOK_KEY`) sont stockées dans des variables d'environnement sécurisées, jamais dans le code source ; la clé de signature fait au moins 32 caractères.
- Hyperswitch tourne en mode test avec des processeurs fictifs : aucune carte réelle n'est débitée.
- Le réseau Docker `hyperswitch_router_net` entre Hyperswitch et le backend est considéré comme de confiance ; l'authenticité des webhooks repose malgré tout sur la signature et la relecture par l'API.
- Le serveur hébergeant Docker est géré et durci par l'infrastructure (hors périmètre applicatif).
- GitHub Actions est utilisé comme seule plateforme CI/CD.

### Exclusions

- Attaques physiques contre l'infrastructure (accès aux serveurs, disques, etc.).
- Compromission de l'installation Hyperswitch elle-même, de son coffre de cartes (`mock_locker` en local) ou des processeurs.
- Routage multi-processeurs : configuré dans le Control Center de Hyperswitch, pas dans le code de l'application.
- Application mobile : connexion, stockage des jetons et protection du binaire, traités par P1 et P4 (`docs/securite/OWASP_MOBILE.md`).
- Vulnérabilités dans les dépendances tierces : signalées par pip-audit/npm audit (workflow `sca.yml`), traitées au cas par cas.

---

## 5. Révisions

| Date       | Version | Auteur | Changement          |
|------------|---------|--------|---------------------|
| 2026-11-30 | 0.1     | P2     | Création initiale   |
| 2026-12-19 | 0.2     | P2     | Passage de Stripe à Hyperswitch (TP2) : flux, T04, T13, nouvelles menaces T18 à T24 |
| 2026-12-19 | 0.3     | P2     | Comptes d'employés (notions du TP3, SSO OpenID Connect) : T25 à T27 |
| 2026-12-19 | 0.4     | P2     | Statuts mis à jour d'après les tests en place : T01, T05, T06, T09, T17, T25 couverts ; T23 couvert (anti-fraude) ; correspondance OWASP dans `docs/securite/OWASP_WEB_API.md` |
| 2026-12-19 | 0.5     | P2     | Tests ajoutés pour T02, T13, T14 et T27 (`test_menaces_automatisees.py`) ; limite de débit propre au webhook (T13) ; 24 menaces sur 27 couvertes, T18, T24 et T26 vérifiées à la main |
| 2026-12-20 | 0.6     | P2     | T18 couvert par un test navigateur (`tests-navigateur/test_t18_csp_paiement.py`, workflow `csp-navigateur.yml`) : la CSP de `nginx.conf.template` bloque script étranger, script inline, fetch, image, formulaire et iframe vers un autre domaine ; 25 menaces sur 27 couvertes. T24 reste partiel (la bascule vers un second processeur est un réglage Hyperswitch, non testé) et T26 aussi (SSO Keycloak, hors application) |
| 2026-12-24 | 0.7     | P2     | Application mobile reprise : flux 4 ter (paiement dans le navigateur du téléphone) ; T28 à T31 (lien de paiement, retour dans l'app, redirections, reçus) couverts ; T32 (télémétrie du SDK Hyperswitch qui reçoit le `client_secret`) constaté pendant l'essai et ouvert ; 30 menaces sur 32 couvertes |
| 2026-12-25 | 0.8     | P2     | T32 couvert : nginx retire le pixel de télémétrie du SDK Hyperswitch et pose une CSP `img-src` sans static.scarf.sh sur le serveur du SDK, test navigateur `test_t32_pixel_scarf.py` ; 30 menaces sur 32 couvertes (restent partielles T24 et T26) |
| 2026-12-26 | 0.9     | P2     | Modèle ajouté au format OWASP Threat Dragon (`secondemand-threat-dragon.json`), avec les mêmes 32 menaces ; T01 et T06 : contre-mesures notées comme en place |
