# OWASP ASVS 5.0 : évaluation de SecOnDemand

Le prof demande d'évaluer l'application avec l'OWASP Application Security
Verification Standard (ASVS). Nous utilisons la version 5.0 (mai 2025), la plus
récente, et sa checklist officielle :
[`asvs/ASVS_5.0_SecOnDemand.xlsx`](asvs/ASVS_5.0_SecOnDemand.xlsx). Chaque
exigence y porte un statut (Pass, Fail, N/A), la preuve et le membre de l'équipe
concerné.

**Périmètre** : niveau 1, les 70 exigences minimales attendues de toute
application web. Évalué le 2026-12-24 sur le code de `main` (et la PR 122 pour
le mobile), les tests en CI et les contrôles du staging du 2026-12-20.

## Résultat

| | Nombre |
|---|---|
| Pass | 49 |
| Fail | 11 |
| N/A (fonction absente de l'application) | 10 |
| **Taux de conformité** (Pass / exigences applicables) | **49/60 = 82 %** |

Les N/A ne sont pas des oublis : l'application n'a ni XML, ni éditeur HTML, ni
WebSocket, ni cookie, et elle n'est pas un serveur d'autorisation OAuth (le SSO
du TP3 concerne le Control Center Hyperswitch).

Points forts : injection (ORM, aucun eval ni appel système), contrôle d'accès
(BOLA, MFA admin), jetons JWT, fichiers (taille, signature PDF, noms serveur),
cryptographie (AES-256-GCM, Argon2, SHA-2), dépendances (délais documentés,
SCA en CI).

## Écarts à corriger

| Exigence | Écart | Porteur | Correctif proposé |
|---|---|---|---|
| V3.4.1 | HSTS configuré dans settings/prod.py (1 an) mais absent des réponses du staging (contrôle du 2026-12-20). À ajouter dans nginx du staging (max-age=31536000). | P4 | Ajouter `Strict-Transport-Security: max-age=31536000` dans le nginx du staging |
| V4.1.1 | JSON de l'API correct (application/json) mais les pages HTML sont servies en text/html sans charset. Correctif : directive « charset utf-8; » dans nginx.conf.template. | P4 | `charset utf-8;` dans `nginx.conf.template` |
| V6.1.1 | Limitation documentée (T01, docstring auth/verrouillage.py : 5 échecs = blocage 15 min par compte, throttle par IP) mais la documentation ne traite pas le blocage malveillant d'un compte : n'importe qui peut bloquer la victime 15 min en connaissant son email. | P1 | Documenter (et limiter) le blocage malveillant : par exemple blocage progressif, ou déblocage par le lien de réinitialisation |
| V6.2.2 | Pas de changement de mot de passe dans une session ouverte : seule la réinitialisation par email existe (auth/urls.py). | P1 | Endpoint `POST /api/auth/mot-de-passe/` (actuel + nouveau) et formulaire dans le profil |
| V6.2.3 | Conséquence de V6.2.2 : pas de formulaire « mot de passe actuel + nouveau ». | P1 | Même correctif que V6.2.2 |
| V6.2.4 | Aucune vérification contre une liste de mots de passe courants (ni CommonPasswordValidator ni AUTH_PASSWORD_VALIDATORS). | P1 | Activer `CommonPasswordValidator` de Django (20 000 mots de passe courants) |
| V6.2.5 | Règle de composition imposée (majuscule, minuscule, chiffre : PASSWORD_PATTERN dans auth/serializers.py), contraire à l'ASVS 5.0. | P1 | Retirer `PASSWORD_PATTERN` ; garder la longueur minimale (idéalement 15) |
| V7.4.1 | Déconnexion : refresh révoqué (blacklist), mais le jeton d'accès reste utilisable jusqu'à son expiration (15 min max, auth/views.py LogoutView). Correctif : liste de révocation des jti d'accès à la déconnexion. | P1 | Révoquer aussi le jti du jeton d'accès à la déconnexion (liste de révocation en cache, 15 min) |
| V12.1.1 | Non vérifiable : la configuration TLS du staging n'est pas dans le dépôt et le staging était éteint le 2026-12-24. À contrôler (testssl.sh) dès qu'il est rallumé : TLS 1.2 et 1.3 seulement. | P4 | Passer testssl.sh sur le staging rallumé |
| V12.2.1 | https://56-228-156-249.sslip.io répond en HTTPS et http redirige en 301, mais le port 8080 reste ouvert en HTTP sur le staging et les sous-domaines sdk./api. renvoient 502 (contrôle du 2026-12-20). | P4 | Fermer le port 8080 au public (ou le rediriger vers HTTPS) ; corriger les 502 des sous-domaines |
| V14.2.1 | Jetons d'API dans l'en-tête et secret de paiement mobile dans le fragment (T28), mais le lien de réinitialisation du mot de passe porte le jeton dans la query string (auth/email.py : ?token=…&uid=…). Correctif : le passer dans le fragment (#). | P1 | Mettre le jeton du lien de réinitialisation dans le fragment `#`, comme le paiement mobile (T28) |

Sept écarts sur onze concernent l'authentification et les sessions (P1) ; quatre
concernent le staging et nginx (P4). Les correctifs de V4.1.1, V6.2.4, V6.2.5 et
V14.2.1 tiennent en quelques lignes.

## Détail par chapitre

### V1. Encodage et assainissement

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V1.2.1 | Pass | React échappe toute valeur insérée dans le DOM ; aucun dangerouslySetInnerHTML (web/src/missions/ui.tsx l'interdit). L'API ne renvoie que du JSON (DRF). | P1/P3 |
| V1.2.2 | Pass | Identifiants vérifiés (UUID) avant d'entrer dans une URL : web/src/missions/api.ts uuid(), mobile/src/payments/api.ts uuid() ; pas d'URL javascript:/data: construite. | P3/P2 |
| V1.2.3 | Pass | JSON produit par les sérialiseurs DRF et JSON.stringify côté client ; aucune concaténation de JavaScript. | Tous |
| V1.2.4 | Pass | Accès base uniquement par l'ORM Django ; aucun raw()/cursor()/extra() hors tests (recherche dans backend/apps). Semgrep en CI (sast.yml). | Tous |
| V1.2.5 | Pass | Aucun appel système (subprocess, os.system) dans backend/apps ; Bandit et Semgrep en CI. | Tous |
| V1.3.1 | N/A | Aucun éditeur WYSIWYG ni HTML saisi par l'utilisateur. | - |
| V1.3.2 | Pass | Aucun eval()/new Function() dans web, mobile ou backend ; règles Semgrep/ESLint en CI. | Tous |
| V1.5.1 | N/A | L'application ne lit aucun XML (pas de lxml, xml.etree ni minidom). | - |

### V2. Validation et logique métier

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V2.1.1 | Pass | Règles d'entrée décrites par les sérialiseurs et publiées dans le schéma OpenAPI (drf-spectacular) ; contrats vérifiés par Schemathesis en CI (schemathesis.yml). | Tous |
| V2.2.1 | Pass | Validation positive côté serveur : sérialiseurs stricts (StrictFieldsMixin refuse toute clé inconnue), choix fermés (perimetre_type, etat), montant lu dans la commande (T17, T20). | P3/P2 |
| V2.2.2 | Pass | Toutes les règles sont dans l'API ; le client (web, mobile) ne fait que de l'affichage. Tests BOLA et prix serveur : test_securite_bola_metier.py. | Tous |
| V2.3.1 | Pass | Machine à états des commandes (missions/models.py) : transitions autorisées seulement dans l'ordre, livraison uniquement par dépôt du rapport, paiement uniquement par webhook signé (T04, T19, T29). | P3/P2 |

### V3. Sécurité du front web

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V3.2.1 | Pass | Réponses /api/ : CSP default-src 'none' + nosniff (infra/nginx/nginx.conf.template) ; rapports PDF servis en Content-Disposition: attachment (rapports/views.py). | P4/P3 |
| V3.2.2 | Pass | Rendu React (textContent) partout ; aucun innerHTML. | P1/P3 |
| V3.3.1 | N/A | L'application n'utilise pas de cookie : jetons JWT envoyés dans l'en-tête Authorization (cookies Secure prévus dans settings/prod.py si l'admin Django est un jour activé). | - |
| V3.4.1 | Fail | HSTS configuré dans settings/prod.py (1 an) mais absent des réponses du staging (contrôle du 2026-12-20). À ajouter dans nginx du staging (max-age=31536000). | P4 |
| V3.4.2 | Pass | Aucun en-tête Access-Control-Allow-Origin : pas de CORS ouvert (pas de django-cors-headers). | Tous |
| V3.5.1 | Pass | Fonctions sensibles appelables seulement avec l'en-tête Authorization: Bearer (non « CORS-safelisted ») : une requête intersite forgée ne peut pas le poser. Pas de cookie de session. | P1 |
| V3.5.2 | Pass | Même raison : l'en-tête Authorization impose une pré-requête CORS, que l'API ne valide pour aucune origine étrangère. | P1 |
| V3.5.3 | Pass | Actions sensibles en POST (connexion, paiement, remboursement, transitions, dépôt de rapport) ; les GET ne modifient rien. | Tous |

### V4. API et services web

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V4.1.1 | Fail | JSON de l'API correct (application/json) mais les pages HTML sont servies en text/html sans charset. Correctif : directive « charset utf-8; » dans nginx.conf.template. | P4 |
| V4.4.1 | N/A | Aucune WebSocket dans l'application. | - |

### V5. Fichiers

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V5.2.1 | Pass | Taille des rapports bornée à 10 Mio (settings RAPPORT_TAILLE_MAX, rapports/validation.py). | P3 |
| V5.2.2 | Pass | Rapports : extension .pdf et signature réelle %PDF-1.x / %PDF-2.0 vérifiées (rapports/validation.py). | P3 |
| V5.3.1 | Pass | Rapports chiffrés (AES-256-GCM) et stockés hors de tout dossier public ; servis uniquement par une vue authentifiée. | P3 |
| V5.3.2 | Pass | Noms de fichier construits par le serveur (rapport-<uuid>.pdf, rapports/models.py) ; le nom fourni par l'utilisateur n'est jamais utilisé. | P3 |

### V6. Authentification

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V6.1.1 | Fail | Limitation documentée (T01, docstring auth/verrouillage.py : 5 échecs = blocage 15 min par compte, throttle par IP) mais la documentation ne traite pas le blocage malveillant d'un compte : n'importe qui peut bloquer la victime 15 min en connaissant son email. | P1 |
| V6.2.1 | Pass | Minimum de 8 caractères (auth/serializers.py, min_length=8). | P1 |
| V6.2.2 | Fail | Pas de changement de mot de passe dans une session ouverte : seule la réinitialisation par email existe (auth/urls.py). | P1 |
| V6.2.3 | Fail | Conséquence de V6.2.2 : pas de formulaire « mot de passe actuel + nouveau ». | P1 |
| V6.2.4 | Fail | Aucune vérification contre une liste de mots de passe courants (ni CommonPasswordValidator ni AUTH_PASSWORD_VALIDATORS). | P1 |
| V6.2.5 | Fail | Règle de composition imposée (majuscule, minuscule, chiffre : PASSWORD_PATTERN dans auth/serializers.py), contraire à l'ASVS 5.0. | P1 |
| V6.2.6 | Pass | Champs type=password (web/src/pages/Connexion.tsx, Inscription.tsx ; secureTextEntry sur mobile). | P1 |
| V6.2.7 | Pass | Coller autorisé, autoComplete current-password / new-password pour les gestionnaires de mots de passe. | P1 |
| V6.2.8 | Pass | Vérification Django check_password avec Argon2, sans troncature ni changement de casse. | P1 |
| V6.3.1 | Pass | Throttle DRF par IP + verrouillage par compte, conformes à la documentation ; test_auth.py::test_connexion_rate_limit, test_auth_mfa_verrouillage.py ; rejoué sous Burp (test 20, 429 à la 6e tentative). | P1 |
| V6.3.2 | Pass | Aucun compte par défaut : le rôle admin n'est jamais donné à l'inscription et se crée en ligne de commande (T25). Les comptes @test.local ne servent qu'aux tests locaux. | P1 |
| V6.4.1 | Pass | Pas de mot de passe initial généré. Jetons de réinitialisation HMAC-SHA256, valables 15 min, invalidés dès que le mot de passe change (auth/tokens.py). | P1 |
| V6.4.2 | Pass | Ni indice de mot de passe ni question secrète. | P1 |

### V7. Sessions

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V7.2.1 | Pass | Jetons vérifiés uniquement par l'API (JWTAuthentication) ; le client ne décide de rien (mobile/src/auth/AuthContext.tsx). | P1 |
| V7.2.2 | Pass | Jetons JWT signés, générés à chaque connexion (SimpleJWT) ; aucune clé statique. | P1 |
| V7.2.3 | N/A | Jetons autoportés (JWT), pas de jetons de référence. | - |
| V7.2.4 | Pass | Nouvelle paire de jetons à chaque connexion et après le code MFA ; rotation du refresh à chaque renouvellement (ROTATE_REFRESH_TOKENS). | P1 |
| V7.4.1 | Fail | Déconnexion : refresh révoqué (blacklist), mais le jeton d'accès reste utilisable jusqu'à son expiration (15 min max, auth/views.py LogoutView). Correctif : liste de révocation des jti d'accès à la déconnexion. | P1 |
| V7.4.2 | Pass | is_active = False refuse immédiatement accès et refresh (CHECK_USER_IS_ACTIVE) ; test_menaces_automatisees.py::test_t27_compte_desactive_perd_jeton_acces_et_refresh. | P1 |

### V8. Autorisation

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V8.1.1 | Pass | Règles d'accès documentées : docs/iam.md (rôles applicatifs), modèle de menaces T10/T11, matrice TRACEABILITY.md. | P1/P3 |
| V8.2.1 | Pass | IsAuthenticated par défaut ; EstAdministrateur (rôle admin + MFA confirmée) sur toute fonction d'administration ; test_securite_bola_metier.py::test_client_refuse_sur_toutes_les_fonctions_admin. | P1 |
| V8.2.2 | Pass | Requêtes filtrées par propriétaire, même 404 pour un objet d'autrui ou inexistant ; 17 tests dans test_securite_bola_metier.py ; Burp tests 01/03. | P3/P2 |
| V8.3.1 | Pass | Contrôle d'accès uniquement dans l'API ; masquer un onglet (web, mobile) n'est que de l'affichage. | Tous |

### V9. Jetons autoportés

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V9.1.1 | Pass | Signature HMAC des JWT vérifiée par SimpleJWT avant toute lecture (bibliothèque SimpleJWT, PyJWT). | P1 |
| V9.1.2 | Pass | Algorithme fixé à HS256 (SIMPLE_JWT.ALGORITHM) ; « none » refusé par la bibliothèque. | P1 |
| V9.1.3 | Pass | Clé de vérification lue dans l'environnement (DJANGO_SECRET_KEY) ; en-têtes jku/x5u/jwk ignorés. | P1 |
| V9.2.1 | Pass | exp vérifiée (accès 15 min, refresh 7 jours) ; test_menaces_automatisees.py (T02). | P1 |

### V10. OAuth et OIDC

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V10.4.1 | N/A | SecOnDemand n'est pas un serveur d'autorisation OAuth (le SSO OIDC du TP3 concerne le Control Center Hyperswitch, via Keycloak). | - |
| V10.4.2 | N/A | Idem : pas de serveur d'autorisation OAuth. | - |
| V10.4.3 | N/A | Idem. | - |
| V10.4.4 | N/A | Idem. | - |
| V10.4.5 | N/A | Idem (rotation des refresh JWT tout de même en place, avec révocation). | - |

### V11. Cryptographie

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V11.3.1 | Pass | Rapports chiffrés en AES-256-GCM (rapports/chiffrement.py, AESGCM de cryptography) ; ni ECB ni PKCS#1 v1.5. | P3 |
| V11.3.2 | Pass | AES-GCM uniquement. | P3 |
| V11.4.1 | Pass | SHA-256 / SHA-512 (HMAC des webhooks, jetons de réinitialisation, clés de cache) et Argon2 ; aucun MD5 ni SHA-1 (Bandit en CI). | Tous |

### V12. Communications sécurisées

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V12.1.1 | Fail | Non vérifiable : la configuration TLS du staging n'est pas dans le dépôt et le staging était éteint le 2026-12-24. À contrôler (testssl.sh) dès qu'il est rallumé : TLS 1.2 et 1.3 seulement. | P4 |
| V12.2.1 | Fail | https://56-228-156-249.sslip.io répond en HTTPS et http redirige en 301, mais le port 8080 reste ouvert en HTTP sur le staging et les sous-domaines sdk./api. renvoient 502 (contrôle du 2026-12-20). | P4 |
| V12.2.2 | Pass | Certificat Let's Encrypt public, valide jusqu'au 2027-03-19 (contrôle du 2026-12-20). | P4 |

### V13. Configuration

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V13.4.1 | Pass | .git exclu des images (backend/.dockerignore) ; /.git/config renvoie la page de l'application, pas le dépôt (contrôlé en local). | P4 |

### V14. Protection des données

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V14.2.1 | Fail | Jetons d'API dans l'en-tête et secret de paiement mobile dans le fragment (T28), mais le lien de réinitialisation du mot de passe porte le jeton dans la query string (auth/email.py : ?token=…&uid=…). Correctif : le passer dans le fragment (#). | P1 |
| V14.3.1 | Pass | Déconnexion : jetons effacés du localStorage (web/src/api.ts clearTokens) et du stockage sécurisé du téléphone, même hors ligne (mobile/src/auth/api.ts). | P1 |

### V15. Code et architecture

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V15.1.1 | Pass | Délais de correction par gravité CVSS documentés : docs/devsecops/GESTION_CORRECTIFS.md, section 3. | P4 |
| V15.2.1 | Pass | pip-audit, npm audit et Trivy sans vulnérabilité ouverte en CI (sca.yml, PR 122 du 2026-12-24) ; Dependabot actif. | P2/P4 |
| V15.3.1 | Pass | Sérialiseurs à champs explicites (ex. UserMeSerializer : id, email, rôle, date) ; aucun fields='__all__' exposé. | Tous |

## Niveau 2 sur les chapitres de la partie paiements (P2)

Pour aller au-delà du minimum, nous avons aussi évalué le niveau 2 des quatre
chapitres qui touchent le plus le paiement : V2 (logique métier), V14 (données
sensibles), V15 (dépendances et architecture) et V16 (journaux et erreurs).
Les lignes correspondantes sont remplies dans le fichier Excel ; l'onglet
STATISTICS reste réglé sur le niveau 1.

**Résultat : 37 Pass et 3 Fail sur 40 exigences (92 %).**

La première évaluation donnait 31 Pass sur 40. Six écarts ont été comblés
le 2026-12-24 :

- trois documents : [classification des données](CLASSIFICATION_DONNEES.md)
  (V14.1.1, V14.1.2), [inventaire des journaux](INVENTAIRE_JOURNAUX.md)
  (V16.1.1) et [fonctions coûteuses](FONCTIONS_COUTEUSES.md) (V15.1.3) ;
- le client Hyperswitch ne suit plus les redirections, qui auraient emporté la
  clé API (V15.3.2) ;
- `Cache-Control: no-store` sur toutes les réponses de l'API (V14.3.2) ;
- en passant, un délai d'attente sur l'appel Groq du chatbot, qui pouvait
  bloquer un worker au-delà du timeout de gunicorn (V15.2.2).

| Chapitre | Pass | Fail |
|---|---|---|
| V2. Validation et logique métier | 7 | 0 |
| V14. Protection des données | 6 | 1 |
| V15. Code et architecture | 10 | 0 |
| V16. Journalisation et erreurs | 14 | 2 |

### Écarts de niveau 2 restants

| Exigence | Écart | Porteur |
|---|---|---|
| V14.2.3 | T32 : le SDK web Hyperswitch (v0.135.0) charge un pixel de télémétrie static.scarf.sh dont le Referer contient le client_secret (constat Playwright du 2026-12-24). Correctif : SDK sans télémétrie ou CSP sur le serveur du SDK. | P2 |
| V16.4.2 | Journal d'audit en lecture seule seulement par convention (commentaire dans audit/models.py) : aucune contrainte en base n'empêche UPDATE ou DELETE. | P1/P4 |
| V16.4.3 | Journaux restés sur l'hôte des conteneurs ; pas d'envoi vers un système séparé (Loki ou autre). Seules les métriques partent vers Prometheus/Grafana. | P4 |

T32 attend une version du SDK sans télémétrie (ou une CSP posée sur le
serveur du SDK) ; l'immuabilité du journal et son envoi vers un système
séparé relèvent de P1 et P4.

### Détail du niveau 2

#### V2. Validation et logique métier

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V2.1.2 | Pass | Cohérence documentée dans le modèle de menaces et les sérialiseurs : périmètre (type + valeur) validé ensemble, montant et devise toujours lus dans la commande (T17, T20). | P3/P2 |
| V2.1.3 | Pass | Limites documentées : anti-fraude par compte (10 paiements/h, blocage après 5 refus, payments/antifraude.py, T23), throttles DRF par IP et par utilisateur (settings), verrouillage de connexion (T01), webhook 300/min (T13). | P2/P1 |
| V2.2.3 | Pass | Combinaisons contrôlées côté serveur : une commande ne se paie qu'en état « en attente de paiement », pour son propriétaire, au montant de l'offre ; un remboursement seulement sur une commande payée (T22). | P3/P2 |
| V2.3.2 | Pass | Limites appliquées comme documentées : test_payments_antifraude.py::test_limite_de_tentatives_par_heure, test_refus_antifraude_ne_prolongent_pas_le_blocage ; WebhookThrottle. | P2 |
| V2.3.3 | Pass | transaction.atomic sur la confirmation de paiement (payments/models.py, services.py), les transitions de mission et le dépôt de rapport (rapports/services.py). | P2/P3 |
| V2.3.4 | Pass | Verrous select_for_update sur la commande (paiement, remboursement, rapport) ; OneToOne Remboursement et ProcessedPaymentEvent unique : pas de double paiement ni double remboursement (test_double_remboursement_refuse). | P2/P3 |
| V2.4.1 | Pass | Throttles anon 100/j, user 1000/j, chat 20/h ; anti-fraude paiement ; Hyperswitch card_testing_guard (3 essais par carte et IP). | Tous |

#### V14. Protection des données

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V14.1.1 | Pass | Données classées en quatre niveaux (N3 Secret à N0 Public), JWT compris : docs/securite/CLASSIFICATION_DONNEES.md. | P2 |
| V14.1.2 | Pass | Exigences par niveau (chiffrement, intégrité, accès, journalisation, cache, tiers, rétention) : docs/securite/CLASSIFICATION_DONNEES.md, section « Règles par niveau ». | P2 |
| V14.2.2 | Pass | Aucun cache serveur des données sensibles : DatabaseCache ne sert qu'aux compteurs (clés hachées, auth/verrouillage.py) ; rapports servis en no-store. | P2/P3 |
| V14.2.3 | Fail | T32 : le SDK web Hyperswitch (v0.135.0) charge un pixel de télémétrie static.scarf.sh dont le Referer contient le client_secret (constat Playwright du 2026-12-24). Correctif : SDK sans télémétrie ou CSP sur le serveur du SDK. | P2 |
| V14.2.4 | Pass | Contrôles appliqués : chiffrement AES-GCM des rapports, filtre FiltreDonneesSensibles sur tous les journaux, purge de l'audit à 90 jours (purger_journal_audit), accès à l'audit réservé aux admins. | P2/P1 |
| V14.3.2 | Pass | Cache-Control: no-store sur toutes les réponses /api/ (infra/nginx/nginx.conf.template), dont le client_secret ; vérifié en local le 2026-12-24. | P2/P4 |
| V14.3.3 | Pass | localStorage du web : uniquement les jetons de session (exception admise) ; mobile : jetons dans le Keystore. | P1 |

#### V15. Code et architecture

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V15.1.2 | Pass | SBOM SPDX généré par Syft à chaque CI (sca.yml, job SBOM) ; dépendances depuis PyPI et npm avec verrous (requirements, package-lock.json). | P2 |
| V15.1.3 | Pass | Fonctions coûteuses recensées avec leurs limites (chatbot, paiement, webhook, connexion, rapports, listes) : docs/securite/FONCTIONS_COUTEUSES.md. | P2 |
| V15.2.2 | Pass | Défenses en place : délai Hyperswitch 10 s, délai Groq 12 s + 1 essai (test_appel_groq_avec_delai_borne), throttle chat 20/h, rapports 10 Mio, pagination 50. | Tous |
| V15.2.3 | Pass | Production sans code de développement : DEBUG=False par défaut, documentation d'API seulement si DEBUG ou API_DOCS_PUBLIQUES (config/urls.py), tests exclus des images. | P4 |
| V15.3.2 | Pass | Client Hyperswitch avec allow_redirects=False : une 3xx devient une erreur, la clé API ne part pas ailleurs (test_payments_client_hyperswitch.py). | P2 |
| V15.3.3 | Pass | StrictFieldsMixin refuse toute clé non prévue ; champs sensibles en lecture seule (T05, T09, T17). | Tous |
| V15.3.4 | Pass | IP réelle = valeur ajoutée par notre nginx (X-Forwarded-For, NUM_PROXIES), jamais la première valeur fournie par le client (audit/utils.py get_client_ip) ; même règle pour les throttles DRF. | P1/P4 |
| V15.3.5 | Pass | TypeScript strict côté client ; types imposés par les sérialiseurs côté serveur ; comparaisons constantes pour les signatures (hmac.compare_digest). | Tous |
| V15.3.6 | Pass | Aucune fusion d'objets venant de l'utilisateur côté JavaScript ; ESLint en CI. | Tous |
| V15.3.7 | Pass | DRF lit le corps JSON et les paramètres d'URL séparément ; aucun mélange query/body/cookie. | Tous |

#### V16. Journalisation et erreurs

| Exigence | Statut | Preuve | Porteur |
|---|---|---|---|
| V16.1.1 | Pass | Inventaire par couche (audit, Django, gunicorn, nginx, métriques, alertes, CI) : format, stockage, accès, conservation ; docs/securite/INVENTAIRE_JOURNAUX.md. | P2 |
| V16.2.1 | Pass | AuditLog : quand (created_at), qui (actor), d'où (ip_address), quoi (action, target, result). | P1/P2 |
| V16.2.2 | Pass | TIME_ZONE = UTC, USE_TZ ; horodatages JSON en UTC avec décalage (+00:00). | Tous |
| V16.2.3 | Pass | Journaux vers la sortie standard des conteneurs et la table d'audit uniquement. | Tous |
| V16.2.4 | Pass | Format JSON une ligne par événement (JsonFormatter), lisible par Loki/ELK. | Tous |
| V16.2.5 | Pass | FiltreDonneesSensibles masque mots de passe, jetons, en-têtes Authorization, cartes, CVC, OTP (audit/journalisation.py) ; client_secret jamais journalisé (constat du 2026-12-24 : 0 occurrence). | P2/P1 |
| V16.3.1 | Pass | Connexions réussies et échouées, déconnexions et réinitialisations journalisées (ActionType). | P1 |
| V16.3.2 | Pass | Refus d'autorisation journalisés (_journaliser_refus sur les transitions, remboursements refusés). | P1/P3 |
| V16.3.3 | Pass | Tentatives de contournement journalisées : webhooks à signature invalide, refus anti-fraude, paiements échoués (PAIEMENT_ECHEC). | P2 |
| V16.3.4 | Pass | Erreurs inattendues et pannes de Hyperswitch journalisées (« Hyperswitch injoignable », HTTP 5xx) ; alertes Grafana. | P2 |
| V16.4.1 | Pass | json.dumps échappe retours à la ligne et caractères de contrôle : pas d'injection de ligne de journal. | Tous |
| V16.4.2 | Fail | Journal d'audit en lecture seule seulement par convention (commentaire dans audit/models.py) : aucune contrainte en base n'empêche UPDATE ou DELETE. | P1/P4 |
| V16.4.3 | Fail | Journaux restés sur l'hôte des conteneurs ; pas d'envoi vers un système séparé (Loki ou autre). Seules les métriques partent vers Prometheus/Grafana. | P4 |
| V16.5.1 | Pass | Message générique sur toute erreur 500 (secure_exception_handler) ; DEBUG=False. | P1 |
| V16.5.2 | Pass | Hyperswitch indisponible : délai de 10 s, réponse 503 neutre au client, webhook renvoyé plus tard (T24, test_creation_paiement_service_indisponible). | P2 |
| V16.5.3 | Pass | Échec sûr : signature vérifiée avant tout traitement, paiement relu auprès de Hyperswitch, transaction annulée en cas d'erreur (T04, T19). | P2 |


## Méthode

Pour chaque exigence, nous avons cherché la mesure dans le code (réglages
Django, sérialiseurs, vues, nginx), puis sa preuve : un test automatisé en CI,
un rejeu Burp, un contrôle du staging, ou à défaut l'absence vérifiée de la
fonction (N/A). Une exigence n'est « Pass » que si la mesure existe et couvre
tout le périmètre ; une mesure partielle compte « Fail », avec l'écart
précisé. Le reste du niveau 2 et le niveau 3 ne sont pas évalués ici.

