<div align="center">

<h1>🔐 SecOnDemand</h1>

<p><strong>Plateforme de services de cybersécurité à la demande</strong><br/>
Test d'intrusion · Surveillance SOC · Audit cloud · Analyse de vulnérabilités</p>

[![CI](https://github.com/SALMA-ESSAOUD/ai-devsecops-python-securite-on-demand/actions/workflows/ci.yml/badge.svg)](https://github.com/SALMA-ESSAOUD/ai-devsecops-python-securite-on-demand/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Django](https://img.shields.io/badge/Django-5.2_LTS-092E20?logo=django&logoColor=white)](https://www.djangoproject.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-7-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose_v2-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![License](https://img.shields.io/badge/Licence-Académique-lightgrey)](README.md)

<p>
  <a href="#-aperçu">Aperçu</a> ·
  <a href="#-architecture">Architecture</a> ·
  <a href="#-installation-et-exécution">Installation et exécution</a> ·
  <a href="#-pipeline-devsecops">Pipeline DevSecOps</a> ·
  <a href="#-documentation">Documentation</a> ·
  <a href="#-sécurité">Sécurité</a> ·
  <a href="#-contribuer">Contribuer</a>
</p>

<sub>Projet 5 — Module « Sécurité des applications et des services » · Cycle ingénieur SIT 3 · UCA FST Marrakech · 2026/2027</sub><br/>
<sub>Équipe : Hind Zabrati · Imane Arrach · Salma Essaoud · Salma Bender</sub>

</div>

---

## 📌 Aperçu

**SecOnDemand** est une plateforme web et mobile qui commercialise des **services de cybersécurité à la demande** : test d'intrusion, surveillance SOC, audit de configuration cloud et analyse de vulnérabilités.

Le projet a deux objectifs indissociables :

| Objectif | Description |
|---|---|
| **Application** | Développer une plateforme fonctionnelle avec panier, commande et paiement simulé via l'orchestrateur open source Hyperswitch (installation locale, processeurs fictifs) |
| **Pipeline DevSecOps** | Concevoir et démontrer une pipeline CI/CD augmentée par l'IA qui met en œuvre les 11 pratiques Tier 1 (Prates & Pereira, 2025) et couvre les référentiels OWASP Top 10 : 2025, API Security Top 10, Mobile Top 10 et Top 10 for LLM Applications |

> ⚠️ Aucune donnée bancaire réelle n'est traitée. Tous les paiements sont simulés avec les cartes de test des processeurs fictifs de Hyperswitch ([procédure](docs/securite/PAIEMENT_HYPERSWITCH.md)).

---

## 🏗️ Architecture

```mermaid
graph TB
    subgraph "Internet"
        U1[🌐 Navigateur<br/>React / Vite]
        U2[📱 Mobile<br/>React Native]
    end

    subgraph "DMZ — Port 8088 en local"
        NX[nginx 1.31<br/>Reverse proxy<br/>En-têtes de sécurité]
    end

    subgraph "Réseau privé Docker"
        BE[🐍 Backend Django<br/>Django REST Framework<br/>gunicorn · non-root]
        FE[⚛️ Frontend React<br/>nginx · non-root]
        DB[(🗄️ PostgreSQL 17<br/>Aucun port exposé)]
    end

    subgraph "Services tiers"
        ST[💳 Hyperswitch<br/>Orchestrateur · mode test]
    end

    U1 -->|HTTPS| NX
    U2 -->|HTTPS| NX
    NX -->|/api/*| BE
    NX -->|/* | FE
    BE <-->|réseau Docker interne| DB
    BE -->|API + clé secrète| ST
    U1 -->|Carte dans l'iframe du SDK| ST
    ST -->|Webhook signé HMAC-SHA512| BE
```

### Modules métier

| Module | Responsabilités |
|---|---|
| **Comptes et accès** | Inscription, authentification JWT, rôles client / administrateur, MFA TOTP |
| **Missions et rapports** | Catalogue des prestations, suivi de l'état, téléchargement sécurisé par lien signé |
| **Paiements** | Montant calculé côté serveur, création du paiement, validation du webhook, reçus et remboursements |
| **Audit et supervision** | Journal d'audit des actions sensibles, métriques Prometheus, tableau de bord et alertes Grafana |
| **Chatbot** | Assistant du site, avec un modèle de langage appelé chez Groq |

---

## 🗂️ Structure du dépôt

```
ai-devsecops-python-securite-on-demand/
│
├── backend/                        # API REST (Django 5.2 + DRF)
│   ├── apps/
│   │   ├── accounts/  auth/        # Utilisateurs, connexion JWT, MFA TOTP
│   │   ├── audit/                  # Journal d'audit
│   │   ├── catalogue/  missions/   # Offres, commandes et suivi des missions
│   │   ├── rapports/               # Rapports chiffrés (AES-256-GCM)
│   │   ├── payments/               # Paiements Hyperswitch, reçus, remboursements
│   │   ├── chatbot/                # Assistant du site
│   │   └── common/  health/        # Code partagé, GET /api/health/
│   ├── config/settings/            # base.py, dev.py, prod.py
│   ├── tests/                      # Tests pytest
│   ├── Dockerfile
│   └── requirements.txt            # Versions figées
│
├── web/                            # Site (React 19, Vite, TypeScript)
│   ├── src/                        # Pages, client API et tests Vitest
│   └── Dockerfile
│
├── mobile/                         # Application React Native (Expo) : voir mobile/README.md
├── tests-navigateur/               # Tests de la CSP dans Chromium (Playwright)
│
├── infra/
│   ├── nginx/                      # Reverse proxy, en-têtes de sécurité, HTTPS
│   ├── prometheus/  grafana/       # Supervision, tableau de bord et alertes
│   ├── terraform-aws/              # Infrastructure AWS
│   └── terraform/                  # Variante Azure
│
├── docs/
│   ├── guide-deploiement.md        # Déploiement local, staging et production
│   ├── threat-model/               # Modèle de menaces STRIDE et traçabilité
│   ├── securite/                   # OWASP, ASVS, ZAP, Burp, paiement, incidents
│   └── devsecops/                  # Pré-commit, correctifs, collaboration
│
├── .github/
│   ├── workflows/                  # Les 14 workflows de la pipeline
│   ├── scripts/                    # Revue de code et tri des alertes par IA
│   └── CODEOWNERS                  # Propriétaire de chaque dossier
│
├── .semgrep/  .gitleaks.toml  .pre-commit-config.yaml   # Règles de sécurité
├── docker-compose.yml              # db, backend, web, nginx, prometheus, grafana
├── docker-compose.hyperswitch.yml  # Raccordement à Hyperswitch (paiement)
├── docker-compose.https.yml        # HTTPS sur le staging
└── .env.example                    # Modèle des variables d'environnement
```

---

## 🚀 Installation et exécution

### Prérequis

- [Git](https://git-scm.com/)
- [Docker](https://docs.docker.com/get-docker/) ≥ 24 avec Docker Compose v2
- 8 Go de mémoire au moins pour lancer aussi Hyperswitch

Les commandes sont écrites pour un terminal Bash. Sous Windows, utiliser Git Bash ou WSL.

### 1. Cloner le dépôt

```bash
git clone https://github.com/SALMA-ESSAOUD/ai-devsecops-python-securite-on-demand.git
cd ai-devsecops-python-securite-on-demand
```

### 2. Configurer l'environnement

```bash
cp .env.example .env
openssl rand -base64 48                       # valeur de DJANGO_SECRET_KEY
openssl rand -base64 32 | tr '+/' '-_'        # clé de chiffrement des rapports
```

Ouvrir `.env` et renseigner :

| Variable | Valeur | Obligatoire |
|---|---|---|
| `DJANGO_SECRET_KEY` | Première valeur générée | Oui |
| `POSTGRES_PASSWORD` | Un mot de passe au choix | Oui |
| `RAPPORTS_CLES` | `v1:` suivi de la deuxième valeur générée | Oui, sinon le dépôt d'un rapport échoue |
| `GRAFANA_ADMIN_PASSWORD` | Un mot de passe au choix | Oui |
| `APP_PORT` | Port du site, `8088` par défaut dans `.env.example` | Déjà rempli |
| `GROQ_API_KEY` | Clé API Groq | Seulement pour le chatbot |
| `HYPERSWITCH_*` et `VITE_HYPERSWITCH_*` | Voir l'étape 5 | Seulement pour le paiement |
| `ALERTES_*` | Voir le [guide de déploiement](docs/guide-deploiement.md) | Seulement pour les e-mails |

Le fichier `.env` ne doit jamais être commité.

### 3. Démarrer l'application

```bash
docker compose up --build -d
docker compose ps                             # les six services doivent être « Up »
```

Les migrations et les quatre offres du catalogue sont créées au premier démarrage.

| Service | Adresse |
|---|---|
| Site | http://localhost:8088 |
| Santé de l'API | http://localhost:8088/api/health/ |
| Documentation de l'API (Swagger) | http://localhost:8088/api/schema/swagger-ui/ |
| Grafana (compte `admin`) | http://localhost:3000 |

### 4. Créer les comptes

Un compte client se crée sur le site, avec la page « Inscription ». Un compte administrateur se crée en ligne de commande :

```bash
docker compose exec backend python manage.py createsuperuser
```

L'administrateur doit ensuite activer le second facteur (MFA) dans le site : sans lui, l'API refuse les pages d'administration.

### 5. Activer le paiement (Hyperswitch)

Sans cette étape, l'application fonctionne, mais le paiement échoue.

1. Installer Hyperswitch, puis récupérer ses clés et configurer le webhook : [guide du paiement](docs/securite/PAIEMENT_HYPERSWITCH.md), sections 2 à 4.
2. Reporter les clés dans `.env`.
3. Relancer l'application avec le deuxième fichier Compose :

```bash
docker compose -f docker-compose.yml -f docker-compose.hyperswitch.yml up --build -d
```

Carte de test acceptée : `4242 4242 4242 4242`, avec une date future et un CVV quelconque.

### 6. Lancer l'application mobile

Prérequis : Node.js 22 ou plus, et Expo Go sur le téléphone.

```bash
cd mobile
cp .env.example .env                          # adresse HTTPS de l'API
npm install
npx expo start
```

Scanner ensuite le QR code avec le téléphone. L'application n'accepte qu'une API en HTTPS. Détails dans [mobile/README.md](mobile/README.md).

### Lancer les tests

Prérequis : Python 3.14 et Node.js 24. Les tests du backend ont besoin de PostgreSQL :

```bash
# Backend
docker run -d --name tests-db -p 5432:5432 -e POSTGRES_USER=test_user \
  -e POSTGRES_PASSWORD=test_password -e POSTGRES_DB=test_db postgres:17-alpine
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export POSTGRES_HOST=localhost POSTGRES_DB=test_db
export POSTGRES_USER=test_user POSTGRES_PASSWORD=test_password
pytest
docker rm -f tests-db

# Site (depuis la racine du dépôt)
cd web && npm ci --ignore-scripts && npm test

# Mobile (depuis la racine du dépôt)
cd mobile && npm ci && npm test
```

### Arrêter l'application

```bash
docker compose down                           # ajouter -v pour effacer aussi les données
```

---

## ⚙️ Pipeline DevSecOps

La pipeline compte 14 workflows GitHub Actions, dans [`.github/workflows/`](.github/workflows/).

| Workflow | Rôle | Déclenchement principal |
|---|---|---|
| `ci.yml` | Lint, tests du backend et du site, construction des images | PR et `main` |
| `sast.yml` | Analyse du code : Semgrep, Bandit, ESLint | PR, `main`, chaque semaine |
| `sca.yml` | Dépendances vulnérables et SBOM | PR, `main`, chaque semaine |
| `secrets.yml` | Recherche de secrets avec Gitleaks | PR, `main`, chaque semaine |
| `trivy.yml` | Analyse des images et des dépendances | PR, `main`, chaque semaine |
| `checkov.yml` | Analyse des Dockerfiles et de Terraform | PR concernée, `main`, chaque semaine |
| `schemathesis.yml` | Tests du contrat de l'API | PR et `main` |
| `csp-navigateur.yml` | Tests de la CSP dans Chromium | Changement de nginx ou de ces tests |
| `mobile.yml` | Contrôles et construction de l'application mobile | Changement dans `mobile/` |
| `ai-review.yml` | Avis d'une IA sur la PR, sans blocage | PR |
| `dast.yml` | Scan ZAP du staging | Chaque semaine, à la main, changement du backend |
| `cd-staging.yml` | Déploiement du staging | Après une CI réussie sur `main` |
| `cd-production.yml` | Déploiement de la production | À la main, avec approbation |
| `projet.yml` | Ajout des issues et des PR au tableau de l'équipe | Nouvelle issue ou PR |

Les actions sont épinglées par leur SHA complet et `pull_request_target` n'est jamais utilisé. Les mêmes contrôles de code et de secrets peuvent tourner avant chaque commit : [installation des hooks](docs/devsecops/PRE_COMMIT.md).

Le déploiement sur AWS avec Terraform est décrit dans le [guide de déploiement](docs/guide-deploiement.md).

---

## 🔒 Sécurité

### Modèle de menaces

Le modèle de menaces (méthode STRIDE, v0.9) est versionné dans [`docs/threat-model/`](docs/threat-model/) : **32 menaces (T01 à T32)**, chacune reliée à sa contre-mesure et à son test dans la [matrice de traçabilité](docs/threat-model/TRACEABILITY.md).

| Catégorie STRIDE | Usurpation | Falsification | Répudiation | Divulgation | Déni de service | Élévation de privilège | Total |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| Menaces | 7 | 8 | 1 | 8 | 4 | 4 | **32** |

**30 menaces sont couvertes** par un test automatisé qui passe en CI ; 2 sont partielles : T24 (panne de Hyperswitch) et T26 (compte du Control Center Hyperswitch).

Exemples de menaces majeures et de leur test :

| ID | Menace | Contre-mesure principale |
|---|---|---|
| T01 | Bourrage d'identifiants | Argon2 · verrouillage après 5 échecs pendant 15 min · limite par IP · MFA |
| T11 | Accès aux objets d'un autre client (BOLA) | Querysets filtrés par propriétaire · UUID · même 404 pour l'objet d'autrui |
| T17, T20 | Modification du montant du paiement | Montant et devise lus dans la commande, côté serveur uniquement |
| T04, T19 | Faux webhook de paiement | Signature HMAC-SHA512 · anti-rejeu · paiement relu auprès de Hyperswitch |

### Décisions de sécurité de l'infrastructure

| Décision | Menace couverte |
|---|---|
| `DEBUG=False` par défaut dans `base.py` | T08 — fuite d'informations techniques |
| `SECRET_KEY` depuis l'env, erreur explicite si absente en prod | T03 — falsification JWT |
| PostgreSQL sans port exposé à l'hôte, réseau Docker isolé `backend_net` | T15 — accès direct à la base |
| Actions CI épinglées par SHA 40 caractères | T16 — compromission de workflow |
| CSP de la page de paiement, testée dans Chromium | T18 — script injecté dans la page de paiement |
| Conteneurs non root (UID 1001 / UID 101) | Durcissement (vérifié par Checkov et Trivy) |
| En-têtes HTTP : `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, COOP/CORP | Durcissement (contrôlé par ZAP) |
| `CODEOWNERS` + template de PR | Revue obligatoire de toute modification |

---

## 📚 Documentation

| Document | Contenu |
|---|---|
| [Guide de déploiement](docs/guide-deploiement.md) | Local, staging et production |
| [Paiement Hyperswitch](docs/securite/PAIEMENT_HYPERSWITCH.md) | Installation, clés, cartes de test |
| [Modèle de menaces](docs/threat-model/THREAT_MODEL.md) | Méthode STRIDE et contre-mesures |
| [OWASP web et API](docs/securite/OWASP_WEB_API.md), [mobile](docs/securite/OWASP_MOBILE.md), [LLM](docs/securite/OWASP_LLM.md) | Mesures et preuves par risque |
| [ASVS](docs/securite/ASVS.md) | Grille de vérification |
| [Résultats ZAP](docs/securite/ZAP_RESULTATS.md) et [Burp](docs/securite/BURP_RAPPORT.md) | Tests dynamiques et manuels |
| [Code généré par IA](docs/securite/CODE_GENERE_IA.md) | Règles de vérification |

---

## 🤝 Contribuer

1. Créer une branche depuis `main`
2. Ouvrir une **pull request** — le template s'affiche automatiquement
3. Remplir la **checklist de sécurité** et indiquer la menace concernée (T01–T32)
4. Les contrôles obligatoires de la pipeline doivent passer
5. La revue du propriétaire de chaque dossier modifié est requise ([CODEOWNERS](.github/CODEOWNERS))

---

## 📄 Licence

Projet universitaire — usage académique uniquement.
Université Cadi Ayyad (UCA) · FST Marrakech · 2026/2027
