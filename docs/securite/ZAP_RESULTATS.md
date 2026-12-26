# Résultats DAST — SecOnDemand ZAP

Propriétaire : P2 (Imane Arrach), avec `dast.yml`.

## Scans locaux du 2026-12-19 (après le paiement Hyperswitch)

- **Cible :** stack locale `http://localhost:8088` (`docker compose` + `docker-compose.hyperswitch.yml`), commit `16fb0d2` (`main`, PR 86 à 90 fusionnées)
- **Outil :** ZAP 2.17.1 (`ghcr.io/zaproxy/zaproxy:stable`), règles `.github/zap/rules.tsv`, alpha incluses (`-a`), comme `dast.yml`
- **Rejouer :** `bash docs/securite/zap-local/zap_local.sh` (baseline, puis scan d'API actif authentifié par JWT à partir de `/api/schema/`)
- **Alertes brutes :** `docs/securite/zap-local/alertes-2026-12-19.json` (les rapports HTML complets restent en local : 800 Ko)

| Scan | Périmètre | FAIL | WARN | PASS |
|---|---|:-:|:-:|:-:|
| Baseline (passif, spider 3 min) | Site (SPA) et requêtes découvertes | 0 | 8 | 62 |
| API actif authentifié (15 min max) | 87 URL du schéma OpenAPI, jeton d'un client neuf | 0 | 7 | 118 |

Aucune injection SQL, commande, XSS, traversée de chemin, SSTI ou XXE confirmée ; aucune trace d'erreur exposée
(règle 90022 en PASS). Sur les routes du paiement (`/api/payments/…`), seules les alertes génériques ci-dessous apparaissent.

## Findings HIGH et MEDIUM

| # | Alerte ZAP | Risque ZAP | Où | Analyse | Verdict |
|---|---|---|---|---|---|
| Z-1 | SQL Injection [40018] | High (confiance Medium) | `POST /api/commandes/`, paramètres `offre` et `perimetre_valeur` | Rejoué à la main : `John Doe' AND '1'='1' --` et `'1'='2'` donnent la même réponse 400 (« n'est pas un UUID valide » / « Nom de domaine invalide »). Les réponses diffèrent seulement parce qu'elles recopient la valeur envoyée. Validation par le serializer et ORM Django paramétré. | **Faux positif** |
| Z-2 | CSP: style-src unsafe-inline [10055] | Medium | Pages du site | Déjà relevé au test Burp 43 : `'unsafe-inline'` est demandé par le SDK Hyperswitch. Les scripts restent limités au site et au SDK (`script-src`), et un script injecté est bloqué (test 44). | Accepté (risque résiduel documenté) |
| Z-3 | Content Security Policy Header Not Set [10038] | Medium | Réponses JSON de `/api/…` | La CSP n'est posée que sur `location /` (pages). Une réponse JSON n'exécute pas de script, mais une CSP minimale sur `/api/` est une défense en profondeur peu coûteuse. | À corriger (Faible) |

## Findings LOW

| # | Alerte ZAP | Où | Recommandation | Propriétaire |
|---|---|---|---|---|
| Z-4 | Erreur serveur 500 [100000], 69 cas | Toute route en `POST` **sans barre finale** (ex. `POST /api/payments/webhook`) | Django lève `RuntimeError` (`APPEND_SLASH` ne peut pas rediriger un POST) : 500 sans trace exposée, mais bruit dans la supervision et alertes 5xx faciles à déclencher. Renvoyer 404 (`APPEND_SLASH = False` en production, ou réécriture nginx). | P4 (settings) |
| Z-5 | Server Leaks Version Information [10036] | Toutes les réponses (`Server: nginx/1.31.10`) | `server_tokens off;` dans `infra/nginx/nginx.conf.template` | P4 |
| Z-6 | Permissions Policy Header Not Set [10063] | Site et API | `add_header Permissions-Policy "camera=(), microphone=(), geolocation=(), payment=(self)" always;` (vérifier le SDK) | P4 |
| Z-7 | Cross-Origin-Embedder/Opener/Resource-Policy [90004] | Site et API | `Cross-Origin-Opener-Policy: same-origin` sans risque ; COEP à tester avec l'iframe du SDK avant de l'activer | P4 |
| Z-8 | Unexpected Content-Type [100001] | Chemins inexistants (`/.env`, `/.htaccess`…) servis par la SPA en `text/html` | Comportement normal d'une SPA (repli sur `index.html`) | — (accepté) |

Informationnelles (sans action) : Authentication Request Identified, Modern Web Application, Non-Storable / Storable
Content, Sec-Fetch-* manquants (en-têtes envoyés par le navigateur, pas par le serveur), Base64 Disclosure sur
`/api/auth/mfa/activer/` (secret TOTP renvoyé volontairement pour l'enrôlement, après authentification), User Agent Fuzzer.

## Actions correctives

| # | Action | Responsable | Statut |
|---|---|---|---|
| Z-1 | Aucune (faux positif) ; à marquer `IGNORE` pour `/api/commandes/` si l'alerte revient en CI | P2 | Analysé |
| Z-2 | `'unsafe-inline'` retiré de `style-src` (limité à `style-src-attr`) | P4 | Corrigé (`91077c8`) |
| Z-3, Z-5, Z-6, Z-7 | En-têtes nginx (CSP minimale sur `/api/`, `server_tokens off`, `Permissions-Policy`, `COOP`) | P4 | Corrigé (`91077c8`, vérifié sur le staging) ; COEP accepté |
| Z-4 | 404 au lieu de 500 pour un POST sans barre finale | P4 | Sans objet en HTTPS (réglages de production) : redirection 301 vers l'adresse avec barre, plus de 500 (vérifié le 2026-12-26). Reste visible avec les réglages de développement |

## Scan sur le staging (job `dast.yml`)

Le scan baseline et le scan authentifié de `dast.yml` visent la VM de staging de P4 (Salma Essaoud). Le scan
authentifié est actif (milliers de requêtes, comptes créés) : à lancer seulement après accord de P4, VM allumée.

- **Date :** 2026-12-19, [exécution 50491963867](https://github.com/SALMA-ESSAOUD/ai-devsecops-python-securite-on-demand/actions/runs/50491963867), lancée à la main sur `main` (commit `e91ae4f`) après accord de P4
- **Cible :** `http://56.228.156.249:8080` (SecOnDemand avec l'overlay Hyperswitch ; API Hyperswitch déplacée sur 8090)
- **Rapports (artifacts) :** `zap-baseline-report`, `zap-authenticated-report`

| Scan | URL | FAIL | WARN | PASS |
|---|:-:|:-:|:-:|:-:|
| Baseline (passif) | 6 | 0 | 7 | — |
| Complet authentifié (actif, JWT du compte `zap@test.local`) | 10 | 0 | 6 | 137 |

Mêmes constats qu'en local : Z-2 (`style-src 'unsafe-inline'`), Z-3 (pas de CSP sur `/api/`), Z-5 (`Server: nginx/1.31.11`),
Z-6 (Permissions-Policy) et Z-7 (COOP, COEP, CORP). Aucune injection ni fuite d'erreur. Une seule alerte nouvelle :

| # | Alerte ZAP | Risque ZAP | Où | Analyse | Verdict |
|---|---|---|---|---|---|
| Z-9 | Bypassing 403 [40038] | Medium | `/assets%20/` (200) alors que `/assets/` répond 403 | Rejoué à la main : la réponse 200 fait 396 octets et c'est la page `index.html` de la SPA (repli `try_files`), pas le listage du dossier. Rien de protégé n'est servi. | **Faux positif** |

Limite : le spider ne voit que les pages du site (SPA) ; le scan d'API à partir du schéma OpenAPI n'est fait qu'en local,
car `/api/schema/` n'est routé qu'en développement. La couverture des routes `/api/` est donc celle des scans locaux ci-dessus.

**Cible depuis le 2026-12-26 :** `https://56-228-156-249.sslip.io`. Le port 8080 n'est plus ouvert de l'extérieur depuis le
passage du staging en HTTPS : les exécutions lancées entre-temps sur l'ancienne adresse sont vertes mais n'ont rien scanné.
`dast.yml` signale désormais ce cas par une annotation et dans le résumé de l'exécution.

### Nouveau scan après les correctifs nginx de P4 (commit `91077c8`)

[Exécution 50505094002](https://github.com/SALMA-ESSAOUD/ai-devsecops-python-securite-on-demand/actions/runs/50505094002), même cible, même jour.

| Scan | URL | FAIL | WARN | PASS |
|---|:-:|:-:|:-:|:-:|
| Baseline (passif) | 6 | 0 | 4 | 66 |
| Complet authentifié | 10 | 0 | 2 | 141 |

Z-2 (`style-src 'unsafe-inline'` remplacé par `style-src-attr`), Z-3 (CSP `default-src 'none'` sur `/api/`), Z-5
(`server_tokens off`) et Z-6 (Permissions-Policy) sont **corrigés**. Z-7 est corrigé pour COOP et CORP ; COEP reste
à `unsafe-none` (choix documenté par P4 : l'iframe du SDK Hyperswitch ne pose pas de CORP), d'où l'alerte 90004 restante.
Z-9 (faux positif) revient, sans action. Les autres avertissements sont informatifs (contenu mis en cache, en-têtes
Sec-Fetch-* envoyés par le navigateur).

Deux points signalés à P4 sur la VM : la CSP cite encore `http://localhost:9050` et `localhost:8080`
(`HYPERSWITCH_SDK_URL` et `HYPERSWITCH_API_URL` à régler sur l'adresse publique, API passée sur 8090), et l'en-tête
`Cross-Origin-Opener-Policy` est envoyé deux fois sur `/api/` (Django `same-origin`, nginx `same-origin-allow-popups`).

### Scan du staging en HTTPS (2026-12-26)

[Exécution 51968728424](https://github.com/SALMA-ESSAOUD/ai-devsecops-python-securite-on-demand/actions/runs/51968728424) sur `main` (commit `e5ad6e2`), cible `https://56-228-156-249.sslip.io`.

| Scan | URL | FAIL | WARN | PASS |
|---|:-:|:-:|:-:|:-:|
| Baseline (passif) | 6 | 0 | 4 | 65 |
| Complet authentifié | 9 | 0 | 2 | 141 |

La règle HSTS (10035) passe dans les deux scans. Avertissements restants : 90004 (COEP, déjà accepté, voir Z-7),
10049, 10109 et 90005 (informatifs), et une alerte nouvelle sur le staging, 40025 (Proxy Disclosure) : ZAP signale
la présence d'un proxy devant l'application. Le staging est bien derrière nginx ; cette alerte reste à analyser.
