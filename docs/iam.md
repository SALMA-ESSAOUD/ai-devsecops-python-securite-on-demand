# Gestion des identités et des accès (Tier 2 — IAM)

## Principe du moindre privilège

Chaque membre de l'équipe dispose uniquement des droits nécessaires à ses tâches.

## Rôles GitHub

| Membre | Rôle GitHub | Justification |
|---|---|---|
| Salma Essaoud (P4) | **Admin** | Gère le dépôt, les secrets CI/CD, les protections de branches |
| Hind Zabrati (P1) | **Write** | Pousse des branches, ouvre des PR sur ses dossiers |
| Imane Arrach (P2) | **Write** | Pousse des branches, ouvre des PR sur ses dossiers |
| Salma Bender (P3) | **Write** | Pousse des branches, ouvre des PR sur ses dossiers |

## Protection de la branche `main`

- Push direct interdit — toute modification passe par une PR
- Au moins **1 approbation** requise (CODEOWNERS)
- CI obligatoire (Lint + Tests + Docker build) avant merge
- Historique linéaire obligatoire (pas de merge commit direct)

## Secrets GitHub Actions

| Secret | Propriétaire | Usage |
|---|---|---|
| `STRIPE_SECRET_KEY` | P4 (admin) | Paiements Stripe en staging |
| `STRIPE_WEBHOOK_SECRET` | P4 (admin) | Vérification webhooks |
| `DJANGO_SECRET_KEY` | P4 (admin) | Clé Django en staging/prod |
| `POSTGRES_PASSWORD` | P4 (admin) | Base de données staging |

Règles :
- Aucun secret ne doit apparaître dans le code ou les logs
- Les secrets sont injectés à l'exécution via les variables d'environnement
- En cas de fuite suspectée : rotation immédiate par P4

## Rôles applicatifs

| Rôle | Droits |
|---|---|
| `client` | Consulter le catalogue, commander, payer, suivre ses missions, télécharger ses rapports |
| `admin` | Tout ce que le client peut faire + gérer le catalogue, mettre à jour les missions, déposer des rapports, consulter le journal d'audit |

## Rôles Cloud (Azure for Students)

| Ressource | Rôle minimal |
|---|---|
| Azure Container Registry | `AcrPush` pour la CI/CD uniquement |
| Azure Database for PostgreSQL | Accès réseau privé, pas d'accès public |
| Azure Key Vault | `Key Vault Secrets User` pour le backend uniquement |
| Azure Storage (rapports) | `Storage Blob Data Contributor` pour le backend uniquement |

## Revue périodique

Les accès doivent être revérifiés à chaque changement d'équipe et avant la soutenance.
