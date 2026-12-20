# Pratiques DevSecOps Tier 1 et Tier 2 : ce que j'ai mis en place

**Imane Arrach (P2)** : paiement, modélisation des menaces, tests dynamiques, dépendances et IA.
Document arrêté le 20 décembre 2026.

---

## Comment lire ce document

Les consignes du projet reprennent la classification de Prates et Pereira (tableau 7) : 11 pratiques **Tier 1**,
indispensables, et 20 pratiques **Tier 2**, importantes. Pour chaque pratique, le professeur demande de montrer
l'objectif, l'outil, son intégration dans le cycle de développement, les résultats obtenus et ce que la pratique
apporte. Un outil installé sans résultat ne compte pas.

Nous étions quatre sur le projet. Je décris ici **ma part**, en distinguant trois cas :

- **Porteuse** : j'ai conçu et mis en place la pratique ;
- **Contributrice** : la pratique appartient à un autre membre, mais j'y ai apporté une pièce précise ;
- **Utilisatrice** : la pratique est celle d'un autre membre, et je l'ai appliquée à mon code.

Les pratiques que personne n'a faites sont signalées comme telles à la fin.

Toutes les preuves citées sont dans le dépôt (`SALMA-ESSAOUD/ai-devsecops-python-securite-on-demand`) : fichier,
test, pull request ou exécution de la pipeline.

### Une preuve qui traverse tout le document : le protocole 6.5

Le soir du 19 décembre, Salma Essaoud (P4) a joué le « protocole 6.5 » : elle a introduit exprès des failles dans
des pull requests pour vérifier que la pipeline les arrête, puis les a retirées. Le code de `main` n'a pas changé
(différence vide entre les commits `4409385` et `a11da6e`). Trois de ces failles touchaient des pratiques que je
porte, et elles ont toutes été arrêtées :

| Faille injectée | Arrêtée par | Pratique |
| --- | --- | --- |
| V4 : le montant du paiement lu dans la requête du client (PR 107) | Mon test `test_montant_envoye_par_le_client_ignore` (CI en échec : `assert 1 == 2700000`) et ma revue IA | Tests de sécurité, revue de code |
| V5 : PyJWT 2.13.0, version vulnérable (PR 108) | Mon workflow `sca.yml` : « Found 15 known vulnerabilities in 1 package » | Scan de vulnérabilités, SCA |
| V2 et V3 : injection SQL et rapport sans contrôle du propriétaire (PR 106) | Semgrep et les tests de P3, **et** ma revue IA, qui a classé les deux en alerte critique | Revue de code |

Je reviens sur chaque cas dans la pratique concernée.

---

## Synthèse

| Pratique | Tier | Mon rôle | Preuve principale |
| --- | --- | --- | --- |
| SAST | 1 | Utilisatrice | `sast.yml` (P3), passé sur toutes mes PR |
| DAST | 1 | **Porteuse** | `dast.yml`, `ZAP_RESULTATS.md`, `BURP_RAPPORT.md` |
| Tests de sécurité automatisés | 1 | **Porteuse** (paiement, chatbot, menaces) | 75 tests dans 8 fichiers |
| Scan de vulnérabilités | 1 | **Porteuse** | `sca.yml` (pip-audit, npm audit) |
| Surveillance continue | 1 | Contributrice | Métriques Prometheus et journal d'audit du paiement |
| Intégration continue | 1 | Contributrice | 3 workflows sur 12, 21 vérifications par PR |
| Modélisation des menaces | 1 | **Porteuse** | `THREAT_MODEL.md` v0.6, 25 menaces sur 27 testées |
| Shift left | 1 | **Porteuse** pour ma partie | Menaces écrites avant le code du paiement |
| Collaboration | 1 | Contributrice | 36 PR fusionnées, relectures croisées |
| Déploiement continu | 1 | Contributrice | Hyperswitch sur le staging (PR 91) |
| Revue de code | 1 | **Porteuse** (revue IA) | `ai-review.yml`, `ai_review.py` |
| SCA | 2 | **Porteuse** | `sca.yml`, SBOM CycloneDX |
| Tests d'intrusion | 2 | **Porteuse** | Campagnes Burp 4.2 (22 tests) et paiement (34 tests) |
| Journalisation | 2 | Contributrice | Actions de paiement dans le journal d'audit |
| Secure coding | 2 | **Porteuse** pour ma partie | `CODE_GENERE_IA.md`, `OWASP_LLM.md` |
| Analyse de risque | 2 | **Porteuse** | Gravité de chaque menace et de chaque faille |
| Recueil des exigences de sécurité | 2 | **Porteuse** | Chaque menace devient une exigence testée |
| Gestion des incidents | 2 | **Porteuse** | `INCIDENT_RESPONSE.md`, `INCIDENT_SCENARIO_4.3.md` |
| Gestion des secrets | 2 | Contributrice | Clés Hyperswitch hors du dépôt, `ROTATION_SECRETS.md` |
| IAM | 2 | Contributrice | Remboursement réservé aux admins, T25 à T27 |
| Audit de sécurité | 2 | **Porteuse** | Bilan des failles vérifié sur `main` et sur le staging |
| Durcissement de l'environnement | 2 | Contributrice | CSP du paiement, vérification du staging |
| Gestion de configuration | 2 | Contributrice | Variables `HYPERSWITCH_*`, réglages dev et prod |
| Gestion des correctifs | 2 | Contributrice | Scan SCA hebdomadaire, suivi des alertes |
| Infrastructure as code | 2 | Contributrice | `docker-compose.hyperswitch.yml` |
| Politiques de sécurité | 2 | Contributrice | Règle « l'IA conseille, l'humain décide » |
| Gestion de versions (VCS) | 2 | Utilisatrice | GitHub, branches et PR obligatoires |
| Conformité continue | 2 | Partielle | Correspondance OWASP tenue à jour |
| Formation sécurité | 2 | Non faite | — |
| IAST | 2 | Non faite | — |
| RASP | 2 | Non faite | — |

---

## Tier 1

### 1. SAST, analyse statique du code

**Mon rôle : utilisatrice.** Le workflow `sast.yml` appartient à Salma Bender (P3). Il lance Semgrep, Bandit et
ESLint à chaque pull request.

**Ce que j'en ai fait.** Toutes mes pull requests (36 fusionnées) sont passées par ce contrôle, et il fallait
qu'il soit vert pour fusionner. Avant chaque push, je lançais aussi `ruff` sur mes fichiers Python, avec la
configuration du projet (`backend/ruff.toml`).

**Résultat.** Pendant le protocole 6.5, Semgrep a bloqué l'injection SQL de la PR 106 : la requête était
construite en collant le texte de l'utilisateur. Le contrôle marche donc sur un cas réel.

**Ce que ça apporte.** Une erreur classique est arrêtée avant même la relecture humaine.

### 2. DAST, tests dynamiques de l'application

**Mon rôle : porteuse.**

**Objectif.** Attaquer l'application pendant qu'elle tourne, comme un attaquant de l'extérieur, pour trouver ce
que l'analyse du code ne voit pas : les en-têtes manquants, les erreurs serveur, la configuration.

**Outils.** OWASP ZAP, en deux passes :

- un scan de base, passif, sur toute l'application ;
- un scan complet, authentifié, sur l'API.

**Intégration.** Le workflow `dast.yml` se lance chaque lundi à 3 h, à la main sur n'importe quelle adresse, ou
quand le code change. La cible saisie à la main n'est jamais insérée telle quelle dans une commande, pour éviter
une injection dans le workflow. Les faux positifs vérifiés sont déclarés dans `.github/zap/rules.tsv`, avec la
raison.

**Résultats** (`ZAP_RESULTATS.md`) :

- le premier scan a remonté 7 alertes ;
- après corrections, il reste 0 échec : le scan de base donne 4 avertissements et 66 contrôles réussis, le scan
  authentifié 2 avertissements et 141 réussis ;
- les en-têtes manquants (Z-2, Z-3, Z-5, Z-6, Z-7) ont été corrigés par P4 dans nginx ;
- l'erreur 500 sur un POST sans « / » (Z-4) est corrigée depuis le 20 décembre ;
- deux alertes étaient des faux positifs, et je l'ai vérifié à la main avant de les déclarer. « SQL Injection »
  ne réagissait pas à une condition vraie puis fausse. « Bypassing 403 » ne contournait rien.

![Exécution du workflow ZAP sur le staging](captures/dast-zap-staging-run.png)

**Ce que ça apporte.** En revérifiant Z-4 à la main, j'ai découvert que le staging tournait avec `DEBUG = True` :
sa page d'erreur affichait la liste des routes et une partie de la configuration. Ni ZAP ni mes campagnes ne
l'avaient vu. Signalé à P4 et corrigé le 20 décembre. Leçon : le scan automatique ne remplace pas la vérification
humaine.

### 3. Tests de sécurité automatisés

**Mon rôle : porteuse** pour le paiement, le chatbot et les menaces sans test.

**Objectif.** Chaque protection doit avoir un test qui la prouve et qui tourne à chaque pull request. Sinon, une
modification peut la casser sans que personne ne le voie.

**Ce que j'ai écrit** (dans `backend/tests/`, lancés par pytest dans la CI) :

| Fichier | Tests | Ce qui est prouvé |
| --- | --- | --- |
| `test_payments_webhook.py` | 16 | Signature HMAC, relecture par l'API, rejeu refusé, montant du client ignoré |
| `test_payments_remboursement.py` | 13 | Admin seulement, un seul remboursement, même en parallèle |
| `test_payments_signature.py` | 8 | Comparaison en temps constant, signature falsifiée refusée |
| `test_payments_antifraude.py` | 7 | Limites par compte, réponse 429 neutre, journal d'audit |
| `test_payments_models.py` | 4 | Unicité des événements traités |
| `test_menaces_automatisees.py` | 6 | T02, T13, T14 et T27 |
| `test_chatbot.py` | 23 | Filtre d'entrée, contrôle de sortie, blocage après 5 refus |
| `tests-navigateur/test_t18_csp_paiement.py` | 2 | T18 dans Chromium : la CSP bloque un script injecté et tout envoi de données |

**Résultat.** Pendant le protocole 6.5 (PR 107), P4 a modifié la création du paiement pour lire le montant envoyé
par le navigateur. Mon test `test_montant_envoye_par_le_client_ignore` a fait échouer la CI : le paiement valait
1 centime au lieu de 27 000 MAD (`assert 1 == 2700000`). La faille n'a pas pu être fusionnée.

Écrire le test de T13 (un flood de faux webhooks) m'a aussi fait trouver une vraie faille. Le webhook héritait de
la limite globale de 100 requêtes anonymes par jour. Or tous les webhooks de Hyperswitch viennent de la même
adresse. Au-delà d'une centaine de paiements dans la journée, les paiements n'auraient plus été confirmés. Le
webhook a maintenant sa propre limite (PR 105).

**Ce que ça apporte.** Une protection qu'on peut casser sans le savoir n'en est pas une. Ces tests rendent les
protections du paiement durables.

### 4. Scan de vulnérabilités

**Mon rôle : porteuse.**

**Objectif.** Savoir si une bibliothèque que nous utilisons a une faille connue, et empêcher qu'elle arrive en
production.

**Outils.** `pip-audit` pour Python, `npm audit` pour le front, et un SBOM CycloneDX (la liste complète des
composants).

**Intégration.** Le workflow `sca.yml` se lance à chaque push, à chaque pull request et chaque lundi à 6 h. Le
scan du lundi sert à attraper les failles publiées après coup sur du code qui ne change pas. Il bloque la fusion si :

- une dépendance Python a une vulnérabilité connue ;
- une dépendance npm a une vulnérabilité de niveau élevé ou critique.

Une exception n'est possible que par la variable `PIP_AUDIT_IGNORE`, avec la raison et une date de revue écrites
dans le fichier. Aujourd'hui, elle est vide. Les rapports sont gardés en artefacts, puis triés par l'IA (voir la
revue de code).

**Résultat.** Pendant le protocole 6.5 (PR 108), P4 a figé PyJWT en version 2.13.0. Le scan a échoué : « Found 15
known vulnerabilities in 1 package » (par exemple PYSEC-2026-4145, corrigée en 2.14.0). Trivy, de P4, l'a aussi
vu.

![Historique du workflow SCA : les exécutions en rouge correspondent à la version vulnérable injectée](captures/gh-sca-runs.png)

**Ce que ça apporte.** Une bibliothèque vulnérable ne peut pas entrer sans qu'on le voie.

### 5. Surveillance continue

**Mon rôle : contributrice.** Prometheus, Grafana et les alertes sont la partie de Hind Zabrati (P1) et de Salma
Essaoud (P4).

**Ce que j'ai ajouté :**

- deux compteurs Prometheus :
  - `secondemand_paiement_antifraude_total{raison}` compte les paiements bloqués par l'anti-fraude ;
  - `chatbot_refus_total{raison}` compte les messages refusés par le chatbot ;
- toutes les actions de paiement dans le journal d'audit : `paiement_initie`, `paiement_confirme`,
  `paiement_echec` et `remboursement`, avec l'acteur, le résultat et l'adresse IP. Un webhook à signature
  invalide y est aussi inscrit.

**Intégration.** L'alerte Grafana « Anomalie de paiement (T17) », écrite par Hind, se déclenche sur mes
événements : plus de 3 paiements échoués ou webhooks mal signés en 15 minutes.

**Résultat.** Après mon test de l'anti-fraude du 19 décembre, la métrique valait 1
(`raison="trop_de_tentatives"`). Le tableau de bord admin montrait aussi les créations de paiement en rafale du
compte suspect.

![Tableau de bord de l'administrateur après le test de l'anti-fraude](captures/app-admin-tableau-de-bord.png)

**Ce que ça apporte.** Un fraudeur qui teste des cartes devient visible, au lieu de passer inaperçu dans la masse.

### 6. Intégration continue

**Mon rôle : contributrice.** Le workflow `ci.yml` et l'organisation de la pipeline sont à P4.

**Ce que j'ai apporté.** Trois des douze workflows sont les miens : `sca.yml`, `dast.yml` et `ai-review.yml`.
Chaque pull request passe 21 vérifications avant d'être fusionnable, puis le propriétaire du code doit
l'approuver (fichier `CODEOWNERS`). Mes workflows utilisent des actions épinglées par empreinte (SHA), et non
par étiquette, pour qu'une action compromise ne puisse pas être remplacée en douce.

![Les 21 vérifications d'une de mes pull requests](captures/pr102-verifications.png)

**Ce que ça apporte.** La sécurité n'est pas une étape à part à la fin : elle est vérifiée à chaque modification.

### 7. Modélisation des menaces

**Mon rôle : porteuse.**

**Objectif.** Se demander ce qu'un attaquant pourrait tenter avant d'écrire le code, pour savoir quoi protéger et
quoi tester.

**Méthode.** STRIDE : usurpation, falsification, répudiation, divulgation, déni de service, élévation de
privilèges.

**Intégration.** `docs/threat-model/THREAT_MODEL.md` a suivi le projet :

- **v0.1** : 17 menaces ;
- **v0.2** : passage de Stripe à Hyperswitch, menaces T18 à T24 ;
- **v0.3** : comptes des employés, d'après le TP3 (T25 à T27) ;
- **v0.4** : statuts revus d'après les tests réellement présents ;
- **v0.5** : 4 tests ajoutés, et les deux fichiers alignés ;
- **v0.6** : T18 testée dans un navigateur (PR 110).

`TRACEABILITY.md` relie chaque menace à sa protection et au nom exact du test qui la prouve.

**Résultat.** 27 menaces, dont **25 couvertes par un test automatisé**. T18 était la plus délicate, car la CSP
n'agit que dans un vrai navigateur. Un test ouvre maintenant Chromium dans la CI (workflow `csp-navigateur.yml`),
avec la vraie CSP lue dans la configuration nginx. Il vérifie qu'un script injecté ne peut ni s'exécuter ni
envoyer de données, alors que le SDK Hyperswitch passe. Les deux autres menaces sont vérifiées à la main, avec la
raison écrite :

- T24 : le basculement entre processeurs de paiement se règle dans le Control Center ;
- T26 : la protection est le SSO de Keycloak, en dehors de notre application.

**Ce que ça apporte.** Le modèle m'a servi de plan de test. Chaque menace est devenue au moins un test Burp ou un
test automatisé.

### 8. Shift left

**Mon rôle : porteuse pour ma partie.**

**Ce que j'ai fait.** La sécurité a été pensée dès le début, avant le code :

- j'ai écrit les menaces du paiement avant le paiement lui-même ;
- chaque protection est arrivée dans la même pull request que son test ;
- les failles trouvées en fin de cycle (Burp, ZAP) ont été corrigées dans le code, avec un test qui empêche
  qu'elles reviennent.

Le choix le plus « shift left » est architectural : le numéro de carte est saisi dans l'iframe de Hyperswitch et ne
touche jamais notre serveur. On ne peut pas faire fuir une donnée qu'on ne reçoit pas. Notre périmètre PCI DSS est
réduit au questionnaire le plus léger (SAQ A).

**Ce que ça apporte.** Corriger une erreur de conception coûte bien moins cher avant d'avoir écrit le code
qu'après la mise en production.

### 9. Collaboration

**Mon rôle : contributrice**, comme chacun dans l'équipe.

**Ce que j'ai fait :**

- **36 pull requests fusionnées**, chacune relue par le propriétaire du code concerné ;
- un rôle de relais entre les tests et les corrections. Quand mes campagnes trouvaient une faille hors de ma
  partie, je la signalais à son propriétaire avec la preuve et la correction proposée : l'en-tête
  `X-Forwarded-For` à Hind et Salma E., le dossier des rapports à Salma E. et Salma B., `DEBUG` sur le staging à
  Salma E. ;
- après chaque correction, je l'ai revérifiée avant de passer le point à « corrigé ».

Le 19 et le 20 décembre, Salma E. a corrigé le staging sur la base de ces signalements, et je l'ai revérifié de
l'extérieur.

**Ce que ça apporte.** Une faille trouvée ne sert à rien si elle n'arrive pas chez la personne qui peut la
corriger.

### 10. Déploiement continu

**Mon rôle : contributrice.** Les workflows `cd-staging.yml` et `cd-production.yml` sont à P4.

**Ce que j'ai apporté.** L'installation de Hyperswitch sur la machine de staging (PR 87 et 91) et le script SQL
des cartes de test (PR 104), que P4 a lancé sur le staging. J'ai aussi vérifié le staging après chaque
déploiement important : en-têtes, page de debug, erreurs serveur, webhook.

**Ce que ça apporte.** Ce qui est testé sur le staging est bien ce qui sera déployé.

### 11. Revue de code

**Mon rôle : porteuse** pour la revue automatique par l'IA.

**Objectif.** Une seconde lecture de chaque pull request, centrée sur la sécurité, en plus de la relecture
humaine.

**Outil.** `.github/scripts/ai_review.py`, appelé par `ai-review.yml`, avec le modèle `qwen/qwen3.8-27b` via
Groq.

**Intégration.** À chaque pull request :

- le script envoie le diff au modèle, avec les règles du projet ;
- il poste un commentaire de revue sur la PR ;
- seuls les fichiers de code sont envoyés (`.py`, `.ts`, `.tsx`, `.yml`), et la taille du diff est limitée.

Règle importante : la revue IA ne bloque jamais la fusion (`continue-on-error`). L'IA conseille, l'humain du
`CODEOWNERS` décide.

J'ai étendu le même principe au tri des alertes (`ai_triage.py`). L'IA classe les alertes ZAP et pip-audit en
« à corriger » ou « probable faux positif », et propose une action. Le compte rendu est dans `TRI_IA.md`.

**Résultats :**

- Pendant le protocole 6.5, la revue IA a classé en « alerte critique » **chacune des failles injectées** :
  - l'injection SQL ;
  - le rapport sans contrôle du propriétaire (BOLA) ;
  - le montant lu dans la requête.
- Il faut le dire honnêtement : les failles injectées portaient un commentaire « vulnérabilité injectée », que le
  modèle a lu. Mais il a aussi expliqué la faille elle-même et proposé la bonne correction.
- La revue s'est aussi trompée. Sur ma PR 102, elle a signalé un risque BOLA qui ne s'appliquait pas : la fonction
  ne sert qu'à écrire le journal. Et sur le staging, le tri IA a conseillé un réglage qui aurait cassé le
  paiement. Dans les deux cas, c'est la relecture humaine qui a tranché.

![La revue IA sur la PR 107 : le montant lu dans la requête du client](captures/pr107-revue-ia.png)

![La revue IA sur la PR 106 : le rapport accessible à tous les clients](captures/pr106-revue-ia.png)

**Ce que ça apporte.** Une relecture de sécurité rapide et systématique. Les erreurs qu'elle fait justifient la
règle qu'elle ne décide jamais seule.

---

## Tier 2

### SCA, analyse des composants (porteuse)

C'est le même workflow que le scan de vulnérabilités (`sca.yml`), plus le **SBOM** : à chaque exécution, la liste
complète des composants est générée au format CycloneDX et gardée en artefact. Si une faille est publiée demain
sur une bibliothèque, on sait tout de suite si nous l'utilisons et dans quelle version.

### Tests d'intrusion (porteuse)

J'ai mené deux campagnes avec Burp Suite, toutes deux rejouables par script :

- **Campagne 4.2**, le 18 décembre (`BURP_RAPPORT.md`) : 22 tests sur les autorisations, le montant, l'état des
  commandes et la connexion. Elle a révélé de vraies failles :
  - le MFA n'était pas imposé (Vuln-07) ;
  - la limite de connexion se contournait avec un en-tête (Vuln-01) ;
  - le compteur de tentatives était coupé entre les processus (Vuln-02).
- **Campagne paiement**, le 19 décembre : 34 tests sur Hyperswitch, tous conformes. On y trouve le montant
  falsifié, le webhook modifié d'un seul caractère, le rejeu, le double remboursement simultané (201 puis 409) et
  le test de cartes volées.

Les trois failles de connexion ont été corrigées par Hind (PR 48). J'ai rejoué les tests le 20 décembre :

| Test | Résultat |
| --- | --- |
| 20 | 429 à la 6e tentative |
| 20b | 429 maintenu malgré `X-Forwarded-For` |
| 23 | Aucun jeton sans le code MFA |

![Test 20 rejoué dans Burp Intruder : 400 cinq fois, puis 429 à la 6e tentative](captures/burp-test-20.png)

En refaisant un paiement complet dans le navigateur pour le rapport, j'ai trouvé deux problèmes que le script ne
voyait pas :

- un paiement fait par le formulaire du SDK ne pouvait pas être remboursé (R-1) ;
- le chatbot affichait une erreur générique quand il bloquait un message (C-1).

Les deux sont corrigés (PR 104).

### Journalisation (contributrice)

Le journal d'audit est la partie de Hind. J'y inscris toutes les actions de paiement et de remboursement, les
refus de l'anti-fraude et les webhooks mal signés. Chaque ligne contient l'acteur, le résultat et l'adresse IP.
Aucune donnée de carte n'y figure, puisque nous n'en recevons jamais.

### Secure coding (porteuse pour ma partie)

- **Le paiement ne fait confiance à rien de ce qui vient de l'extérieur :**
  - le montant est relu dans la commande ;
  - un webhook signé est quand même relu auprès de l'API de Hyperswitch ;
  - l'identifiant de paiement est vérifié contre une liste blanche de caractères avant d'être placé dans une URL.
- **`CODE_GENERE_IA.md`** donne les règles pour relire le code écrit avec l'IA, avec des exemples réels du projet.
- **`OWASP_LLM.md`** relie le chatbot aux 10 risques OWASP des LLM (édition 2025) :
  - injection de prompt ;
  - fuite du prompt système, détectée par un mot « canari » ;
  - sortie contrôlée avant affichage ;
  - aucun outil ni accès à la base pour le modèle.

### Analyse de risque (porteuse)

Chaque menace du modèle et chaque faille trouvée a une gravité, d'information à élevée. C'est cette gravité qui a
fixé l'ordre des corrections : le MFA et le contournement de la limite de connexion (élevée) avant les en-têtes
(faible).

### Recueil des exigences de sécurité (porteuse)

Le modèle de menaces sert de liste d'exigences. Chaque menace donne une exigence (par exemple : « le montant ne
vient jamais du navigateur »), et chaque exigence a un test dans `TRACEABILITY.md`.

### Gestion des incidents (porteuse)

J'ai écrit la procédure `INCIDENT_RESPONSE.md` et le scénario `INCIDENT_SCENARIO_4.3.md`. Ce scénario rejoue un
bourrage d'identifiants suivi de la compromission d'un compte client, et je l'ai exécuté le 18 décembre sur
l'application locale. Il a mis en évidence des écarts entre la procédure et la réalité, dont le contournement de la
limite par `X-Forwarded-For`, aujourd'hui corrigé.

### Gestion des secrets (contributrice)

Les clés de Hyperswitch (clé d'API, clé publique, clé de signature des webhooks) ne sont jamais dans le dépôt.
Elles passent par des variables d'environnement, et `.env.example` n'en donne que les noms. La procédure de
rotation (`ROTATION_SECRETS.md`) est écrite avec Salma B. Gitleaks (P3) vérifie à chaque PR qu'aucun secret n'est
publié.

### IAM, gestion des identités et des accès (contributrice)

- Le remboursement est réservé aux administrateurs. Depuis la PR 112 de Hind (T25), un administrateur doit aussi
  avoir confirmé sa MFA : sinon toute fonction admin, remboursement compris, répond 403, même avec un mot de passe
  volé. J'ai adapté mes scripts de campagne en conséquence (PR 113) ; la campagne paiement relancée reste à 34
  contrôles conformes sur 34.
- Un compte désactivé perd tout de suite son jeton d'accès et son jeton de rafraîchissement (T27, prouvé par un
  test).
- Pour les employés, j'ai ajouté au modèle de menaces trois cas tirés du TP3 :
  - le vol d'un compte admin (T25) ;
  - le vol d'un compte du Control Center de Hyperswitch (T26) ;
  - l'employé parti qui garde ses accès (T27).

### Audit de sécurité (porteuse)

Le bilan des failles du rapport (`RAPPORT_P2.md`, section 5) reprend tout ce que ZAP, Burp et mes vérifications
ont trouvé. J'ai vérifié chaque statut dans le code de `main` et, quand c'était possible, directement sur le
staging. Aujourd'hui, toutes les failles trouvées sont corrigées.

### Durcissement de l'environnement (contributrice)

Les en-têtes nginx, dont la CSP, sont à P4. Pour la page de paiement, la CSP n'autorise que nos fichiers et ceux
de Hyperswitch : un script étranger ne peut ni être chargé ni envoyer de données ailleurs (T18). Je l'ai vérifié
dans le navigateur pendant la campagne paiement (test 44), puis automatisé dans la CI (PR 110). J'ai aussi trouvé que le staging tournait en mode debug, et vérifié qu'il était corrigé.

### Gestion de configuration (contributrice)

Toute la configuration du paiement passe par des variables d'environnement, documentées dans `.env.example` :
adresse de l'API, clés, profil. La même image tourne en local, sur le staging et en production, et seuls les
réglages changent. Les réglages de production (`config.settings.prod`) refusent de démarrer sans clé secrète.

### Gestion des correctifs (contributrice)

Dependabot (P3) propose les mises à jour. Mon scan SCA du lundi attrape les failles publiées entre deux
modifications du code, et il bloque toute PR qui ferait entrer une version vulnérable.

### Infrastructure as code (contributrice)

Terraform et Checkov sont à P4. J'ai décrit en code l'installation de Hyperswitch
(`docker-compose.hyperswitch.yml`), pour qu'elle se reproduise à l'identique en local et sur le staging.

### Politiques de sécurité (contributrice)

J'ai écrit la règle d'usage de l'IA dans le projet, appliquée aux trois usages (chatbot, revue, tri) : **l'IA
conseille, elle ne décide jamais.** La revue ne bloque pas la fusion, le tri ne modifie aucun réglage, et le
chatbot n'a ni outil ni accès aux données.

### Gestion de versions (utilisatrice)

Tout passe par GitHub : une branche par sujet, une pull request, les vérifications puis l'approbation du
propriétaire. Je n'ai jamais poussé directement sur `main`.

### Conformité continue (partielle)

`OWASP_WEB_API.md` relie chaque risque du Top 10 web 2025 et de l'API Security Top 10 2023 à sa protection et à sa
preuve. Je l'ai mis à jour à chaque correction. Il reste un point partiel, A04 : le staging n'a pas de HTTPS. Mais
cette correspondance est tenue à la main : aucun outil ne vérifie la conformité automatiquement, d'où le statut
« partielle ».

---

## Ce qui n'a pas été fait, et pourquoi

| Pratique | Pourquoi |
| --- | --- |
| Formation sécurité | Pas de formation organisée dans l'équipe. Les TP du module en ont tenu lieu. |
| IAST | Il faut un agent dans l'application pendant les tests. Les outils pour Python sont rares et payants ; le couple tests automatisés et DAST couvre déjà le besoin. |
| RASP | Même raison. Pour une application de cette taille, la limite de débit, l'anti-fraude et les alertes donnent une protection comparable à l'exécution. |

Et dans ce qui est fait, deux limites restent :

- le staging est servi en HTTP, sans certificat ;
- deux menaces sur 27 sont vérifiées à la main et non par un test automatique : T24 (la bascule vers un second
  processeur est un réglage Hyperswitch) et T26 (SSO Keycloak, en dehors de l'application).
