# Gestion des identités et des accès (Tier 2 — IAM)

## Principe du moindre privilège

Chaque identité (membre de l'équipe, workflow CI/CD, conteneur, machine
cloud, utilisateur de l'application) dispose uniquement des droits
nécessaires à sa tâche. Ce document est revu à chaque changement
d'équipe et avant la soutenance (dernière revue : 20 décembre 2026).

## 1. GitHub

### Rôles sur le dépôt

| Membre | Rôle GitHub | Justification |
|---|---|---|
| Salma Essaoud (P4) | **Admin** | Gère le dépôt, les secrets CI/CD et les protections de branche |
| Hind Zabrati (P1) | **Write** | Pousse des branches, ouvre des PR ; ne peut ni modifier les réglages ni lire les secrets |
| Imane Arrach (P2) | **Write** | Idem |
| Salma Bender (P3) | **Write** | Idem |

Un seul administrateur : les réglages du dépôt et les secrets ne sont
modifiables que par P4.

### Protection de la branche `main`

- Push direct interdit : toute modification passe par une pull request.
- Au moins **1 approbation** d'un membre ayant les droits d'écriture ;
  l'auteur ne peut pas approuver sa propre PR.
- Fichier `.github/CODEOWNERS` : chaque dossier a un responsable
  (P1 : `accounts/`, `auth/`, `audit/` et les pages d'authentification ;
  P2 : `payments/` ; P3 : `catalogue/`, `missions/`, `rapports/` ;
  P4 : `.github/`, `infra/`, Dockerfiles et le reste par défaut).
- Contrôles obligatoires avant fusion : CI (ruff, pytest, build), SAST
  (Semgrep, Bandit, ESLint), secrets (Gitleaks), SCA/SBOM, Trivy,
  Checkov, Schemathesis.
- Fusion par commit de merge (l'historique conserve la trace de chaque PR).

### Secrets GitHub Actions

| Secret | Utilisé par | Usage |
|---|---|---|
| `STAGING_HOST`, `STAGING_USER`, `STAGING_SSH_KEY` | `cd-staging.yml` | Connexion SSH par clé à la VM de staging |
| `PROD_HOST`, `PROD_USER`, `PROD_SSH_KEY` | `cd-production.yml` | Connexion SSH par clé à la VM de production |
| `GROQ_API_KEY` | `ai-review.yml`, `dast.yml`, `sca.yml` | Assistant IA de tri des rapports et de revue |
| `PROJET_TOKEN` | `projet.yml` | Ajout des tickets au tableau GitHub Projects |
| `GITHUB_TOKEN` (automatique) | workflows | Jeton éphémère limité au dépôt |

Les clés applicatives (`DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD`, clés
Hyperswitch `HYPERSWITCH_API_KEY` et `HYPERSWITCH_WEBHOOK_KEY`,
`GRAFANA_ADMIN_PASSWORD`) ne sont **pas** dans GitHub : elles vivent
dans le fichier `.env` de chaque machine, jamais commité (voir
`.env.example` et `docs/securite/ROTATION_SECRETS.md`).

### Permissions des workflows

- Chaque workflow déclare un bloc `permissions:` explicite, par défaut
  `contents: read`.
- Les droits d'écriture sont accordés au niveau du job qui en a besoin
  uniquement (`pull-requests: write` pour la revue IA,
  `security-events: write` pour l'envoi des résultats SARIF).
- Les actions tierces sont épinglées par SHA de commit (40 caractères).

Règles :
- Aucun secret ne doit apparaître dans le code ou les logs (Gitleaks
  bloque la PR, les journaux JSON masquent les valeurs sensibles).
- En cas de fuite suspectée : rotation immédiate par P4, procédure
  `docs/securite/ROTATION_SECRETS.md`.

## 2. Application

### Rôles applicatifs

| Rôle | Droits |
|---|---|
| `client` | Consulter le catalogue, commander, payer, suivre ses missions, télécharger ses rapports — uniquement ses propres objets (404 sur ceux des autres) |
| `admin` | Gérer le catalogue, mettre à jour les missions, déposer des rapports, rembourser, consulter le journal d'audit et le tableau de bord |

- L'inscription crée toujours un `client` : le rôle n'est ni envoyé ni
  modifiable par l'utilisateur. Un `admin` est créé en ligne de commande.
- Refus par défaut : `IsAuthenticated` est la permission globale ; une
  règle Semgrep du projet (`secondemand-allowany-hors-liste`) refuse tout
  `AllowAny` hors des fichiers revus : authentification (inscription,
  connexion, MFA, réinitialisation), catalogue en lecture, health,
  webhook de paiement et schéma OpenAPI.
- MFA TOTP : la connexion d'un compte qui l'a activée se fait en deux
  étapes. Pour un administrateur elle est obligatoire et exigée par l'API :
  sans appareil TOTP confirmé, toute fonction d'administration répond 403
  (`EstAdministrateur`, PR #112) ; son jeton ne sert qu'à configurer la MFA.
  Un nouvel administrateur configure sa MFA dès sa création.
- Codes TOTP faux : l'attente entre deux essais double à chaque échec (1 s,
  2 s, 4 s…) et l'API l'annonce (429, `Retry-After`). Pas d'attente pendant
  l'activation. `TOTP_EMETTEUR` donne un nom différent par environnement dans
  l'application d'authentification.
- Comptes désactivés (`is_active = False`) : jeton d'accès et refresh
  refusés immédiatement.
- Jetons : accès 15 minutes, refresh 7 jours avec rotation et liste noire.

### Mots de passe et sessions

- Nouveau mot de passe (`AUTH_PASSWORD_VALIDATORS`) : 12 à 128 caractères,
  sans règle de composition ni expiration. Refusés : mots de passe courants et
  leurs variantes (« Password1234! »), 20 000 mots de passe divulgués de 12
  caractères ou plus (`docs/asvs/generer_liste_mots_de_passe.py`), mots proches de l'e-mail, et mots liés
  au projet : `secondemand`, `cybersecurite`, `administrateur`
  (`backend/apps/auth/validateurs.py`). Les anciens mots de passe restent
  valables jusqu'à leur prochain changement.
- Changement depuis le profil (`POST /api/auth/mot-de-passe/`) : mot de passe
  actuel exigé. Un changement ou une réinitialisation ferme toutes les
  sessions, accès et refresh compris.
- Déconnexion : la session est fermée immédiatement, jeton d'accès compris.
  Les autres appareils restent connectés ; leur nombre n'est pas limité.
- Essais répétés : 5 échecs en 15 minutes bloquent le compte 15 minutes
  (mot de passe, code TOTP, mot de passe de confirmation), et 5 requêtes par
  15 minutes et par IP à la connexion. Un tiers peut donc bloquer
  volontairement un compte : risque accepté, car le blocage est court, ne
  ferme pas les sessions ouvertes et déclenche une alerte Grafana.
- Lien de réinitialisation : jeton dans le fragment de l'URL (`#token=`),
  jamais transmis au serveur ni écrit dans les journaux nginx.
  Il est valable 15 minutes et cesse de l'être si le mot de passe ou l'adresse
  change.
- Changement d'adresse e-mail (`POST /api/auth/email/`) : mot de passe actuel
  exigé, puis confirmation par un lien envoyé à la nouvelle adresse (15 minutes,
  usage unique). L'ancienne adresse est prévenue. 5 demandes par compte en
  15 minutes ; la réponse ne révèle pas si l'adresse est déjà prise.
- Secret TOTP chiffré en base (AES-256-GCM, clé `TOTP_CLES` ou dérivée de
  `DJANGO_SECRET_KEY`).
- Journal d'audit en ajout seul, imposé par un déclencheur PostgreSQL ; seules
  les entrées de plus de 30 jours peuvent être purgées.

### Base de données et conteneurs

- PostgreSQL n'expose aucun port hors du réseau Docker interne ;
  il n'est joignable que par le backend.
- Les conteneurs backend (`appuser`) et web (`nginx`) tournent avec un
  utilisateur non root.
- Prometheus n'est pas exposé ; Grafana est protégé par mot de passe,
  inscription désactivée.

## 3. Cloud (AWS, staging)

Le cahier des charges désigne Azure ; la vérification Azure for Students
ayant été refusée, le staging tourne sur AWS (`infra/terraform-aws/`,
voir `docs/guide-deploiement.md`). La configuration Azure
(`infra/terraform/`) reste disponible et suit les mêmes règles.

| Ressource | Règle de moindre privilège |
|---|---|
| Rôle IAM de l'instance EC2 (`secondemand-staging-role`) | Aucune permission AWS : la VM n'appelle aucune API AWS |
| Groupe de sécurité | Entrées limitées à SSH (22, clé uniquement), site (8080) et Grafana (3000, restreint à l'IP de l'opérateur) |
| Accès SSH | Par clé uniquement, mot de passe désactivé ; la clé privée du CD n'est que dans les secrets GitHub |
| Identifiants Terraform | Sur le poste de P4 uniquement ; `terraform.tfvars` et `*.tfstate` jamais commités |

## Revue périodique

Les accès sont revérifiés à chaque changement d'équipe et avant la
soutenance : rôles GitHub, liste des secrets, CODEOWNERS, comptes
`admin` de l'application et règles du groupe de sécurité.
