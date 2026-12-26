# Guide de déploiement — SecOnDemand (P4)

Ce guide explique comment lancer SecOnDemand en local, comment le staging
cloud est prévu, et comment les déploiements staging et production
fonctionnent. Il est écrit pour que n'importe quel membre de l'équipe
puisse déployer sans dépendre d'une seule personne.

## 1. Lancement local (Docker Compose)

Prérequis : Docker avec le plugin Compose, et un clone du dépôt.

```bash
cp .env.example .env
docker compose up --build -d
docker compose ps
```

Points de contrôle :

- Site : http://localhost:8080
- Grafana : http://localhost:3000 (dashboard « SecOnDemand — Supervision »)
- Santé du backend : http://localhost:8080/api/health/

Les six conteneurs doivent être `Up` : base PostgreSQL, backend, web,
nginx frontal, Prometheus et Grafana.

### Piège connu : `ALLOWED_HOSTS`

Prometheus appelle le backend par son nom Docker `backend`. La variable
`ALLOWED_HOSTS` du fichier `.env` doit donc contenir `backend` :

```ini
ALLOWED_HOSTS=localhost,127.0.0.1,backend
```

Sans cela, Django répond `400 Bad Request` à Prometheus, la cible passe
en `down` et les panneaux Grafana restent vides. Après correction,
redémarrer le backend : `docker compose up -d backend`.

Le fichier `.env` ne doit jamais être commité.

### Recevoir les alertes Grafana par e-mail

Sans réglage, les alertes ne sont visibles que dans Grafana. Pour les
recevoir, compléter le `.env` de la machine :

```ini
ALERTES_SMTP_ACTIF=true
ALERTES_EMAIL="premiere@exemple.test;deuxieme@exemple.test"
ALERTES_SMTP_HOTE=smtp.exemple.test:587
ALERTES_SMTP_UTILISATEUR=compte-d-envoi
ALERTES_SMTP_MOT_DE_PASSE=mot-de-passe-d-application
ALERTES_SMTP_EXPEDITEUR=compte-d-envoi@exemple.test
GRAFANA_URL=http://adresse-de-grafana:3000
```

Utiliser un mot de passe d'application propre à cet envoi, jamais le mot de
passe d'une boîte personnelle. Appliquer avec `docker compose up -d grafana`
(sur le staging, avec les mêmes fichiers `-f` que `cd-staging.yml`), puis
vérifier dans Grafana : Alerting > Contact points > `equipe-secondemand` >
Test. Le chiffrement TLS est exigé (`ALERTES_SMTP_STARTTLS`).

Sur le staging, le port 3000 n'accepte que l'adresse autorisée : sinon, passer
par `ssh -L 3001:localhost:3000 <utilisateur>@<adresse>` puis
http://localhost:3001. Une erreur `i/o timeout` au test signifie que la sortie
vers le port 587 est bloquée (règle `SMTP sortant` du security group).

### Envoyer les e-mails de compte

Les liens « mot de passe oublié » et « changement d'adresse » partent par le
même serveur : les variables `ALERTES_SMTP_*` ci-dessus suffisent, avec
`ALERTES_SMTP_ACTIF=true`. Appliquer avec `docker compose up -d backend`.

- Adresse des liens : `FRONTEND_URL` (par défaut `http://localhost:8080`). Avec
  `docker-compose.https.yml`, elle est déduite de `SITE_DOMAIN`.
- Sans serveur SMTP, rien n'est envoyé. Le message est seulement affiché dans les
  logs du backend avec `config.settings.dev`.
- En cas d'échec, le site répond comme d'habitude et le backend journalise
  « Échec d'envoi d'un e-mail de compte ».

## 2. Staging cloud AWS (Terraform)

Le cahier des charges désigne Azure comme fournisseur de référence,
avec une architecture transposable à un autre fournisseur grâce à
Terraform. La vérification académique Azure for Students ayant été
refusée pour le domaine universitaire de l'équipe, le staging a été
mis en service sur AWS, comme le cahier le permet : seuls les fichiers
Terraform changent, les workflows de déploiement restent les mêmes.

L'infrastructure staging est décrite en Terraform dans
`infra/terraform-aws/` : **une seule instance EC2** (région
`eu-north-1`, type `m7i-flex.large`, Ubuntu 22.04) qui héberge la même
pile Docker Compose qu'en local, soit les six conteneurs sur la même
machine. Le groupe de sécurité expose le SSH (22, par clé uniquement,
sans mot de passe), le site (8080) et Grafana (3000). Le type
`m7i-flex.large` est celui validé à la mise en service le
18 décembre 2026, le plan gratuit du compte ayant refusé `t3.medium`.

Procédure :

```bash
cd infra/terraform-aws
cp terraform.tfvars.example terraform.tfvars   # remplir localement, jamais commité
terraform init
terraform plan      # relire le plan avant tout apply
terraform apply
terraform output    # staging_url, grafana_url, staging_ssh
```

Règles de sécurité :

- `terraform.tfvars` et les fichiers d'état (`*.tfstate`) ne sont
  jamais commités.
- `ssh_source_address` vaut `0.0.0.0/0` parce que le CD staging se
  connecte depuis les runners GitHub Actions, dont les adresses IP
  changent à chaque exécution. L'accès reste protégé par clé SSH
  uniquement. Hors CD, restreindre à un `/32`.
- Restreindre `grafana_source_address` à l'adresse IP publique de
  l'opérateur en `/32`.
- Arrêter l'instance quand elle ne sert pas aux tests, pour préserver
  les crédits cloud :

```bash
aws ec2 stop-instances --instance-ids <id-de-l-instance>
aws ec2 start-instances --instance-ids <id-de-l-instance>
```

Tous les services du `docker-compose.yml` sont en
`restart: unless-stopped` : au redémarrage de l'instance, le site
revient tout seul sur la même adresse, sans relancer le workflow CD.
Vérifier `http://<adresse>:8080/api/health/` avant de transmettre
l'URL pour des tests.

## 3. Déploiement continu staging

Workflow : `.github/workflows/cd-staging.yml`.

- Déclenchement : automatique à chaque push sur `main` touchant le
  backend, le web, `docker-compose.yml`, `infra/` ou le workflow
  lui-même ; déclenchement manuel possible.
- Secrets GitHub requis : `STAGING_HOST`, `STAGING_USER`,
  `STAGING_SSH_KEY`.
- Le job se connecte en SSH à la VM, met à jour le code
  (`git pull origin main` dans `/opt/secondemand`), reconstruit la pile
  (`docker compose up -d --build`), puis vérifie
  `http://localhost:8080/api/health/` avant de déclarer le déploiement
  réussi. En cas d'échec, il affiche l'état des conteneurs et les logs
  du backend.
- Le fichier `.env` de la VM est créé une seule fois à la main sur la
  VM et n'est jamais écrasé par le déploiement.
- Tant que les secrets n'existent pas, le job se termine en
  avertissement sans échouer : un push sur `main` ne doit pas afficher
  un échec alors que rien n'est cassé.
- La clé privée du secret `STAGING_SSH_KEY` doit être collée complète,
  en-tête et pied inclus ; une clé tronquée fait échouer la connexion
  SSH du job.

Le déploiement staging a été validé de bout en bout le
18 décembre 2026 : workflow CD au vert, site accessible sur le port
8080 et contrôle de santé `{"status":"ok"}`. L'instance a ensuite été
arrêtée pour préserver les crédits, en attendant les tests DAST.

Une fois le staging en ligne, son URL est transmise à la personne
chargée des tests DAST (ZAP) et Burp.

## 4. Déploiement production

Workflow : `.github/workflows/cd-production.yml`.

- Déclenchement : **manuel uniquement** (`workflow_dispatch`), jamais
  automatique.
- L'environnement GitHub `production` exige une approbation manuelle
  (Required reviewers) avant l'exécution du job.
- Secrets GitHub requis : `PROD_HOST`, `PROD_USER`, `PROD_SSH_KEY`.
- Même mécanique SSH que le staging, même vérification de santé, même
  comportement en avertissement tant que les secrets sont absents.
- L'environnement `staging`, lui, ne doit pas exiger d'approbation :
  le staging se déploie automatiquement.

## 5. Portes de qualité liées au déploiement

Avant tout déploiement, la pipeline applique les contrôles du cahier
des charges : tests, SAST, SCA, détection de secrets (Gitleaks),
analyse des images et du système de fichiers (Trivy, blocage sur
vulnérabilité critique corrigeable) et analyse de l'infrastructure
(Checkov sur les Dockerfiles, les workflows et Terraform, exceptions
documentées dans `checkov.yml`).

La durée mesurée de la pipeline et la méthode de mesure sont dans
`docs/pipeline-duree.md` (exigence ENF-Q05 : moins de 15 minutes).
