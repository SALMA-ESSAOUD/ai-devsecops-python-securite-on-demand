# Politique de sécurité — SecOnDemand

Projet académique (FST Marrakech, cycle ingénieur SIT 3). Aucune donnée bancaire réelle n'est traitée : les paiements passent par une installation locale de Hyperswitch en mode test, avec des processeurs fictifs.

## Signaler une vulnérabilité

Ce dépôt est **public**. Ne décrivez jamais une faille exploitable dans un ticket, une pull request ou un commentaire.

Utilisez le **signalement privé** de GitHub : onglet *Security*, puis *Report a vulnerability* ([lien direct](https://github.com/SALMA-ESSAOUD/ai-devsecops-python-securite-on-demand/security/advisories/new)).

Indiquez si possible :

- le composant touché (authentification, paiements, catalogue et missions, rapports, infrastructure, chatbot) ;
- les étapes de reproduction et l'impact ;
- la version (commit ou branche).

## Délais de traitement

| Étape | Délai |
|---|---|
| Accusé de réception | 48 heures |
| Évaluation de la gravité (CVSS) | 5 jours |
| Correctif | Selon la gravité : 48 heures (critique), 7 jours (haute), 30 jours (moyenne) |

La procédure interne est décrite dans [docs/securite/INCIDENT_RESPONSE.md](docs/securite/INCIDENT_RESPONSE.md).

## Versions prises en charge

Seule la branche `main` reçoit des correctifs de sécurité.

## Contrôles automatiques

Chaque pull request passe par les tests de sécurité, l'analyse statique (Semgrep, Bandit, ESLint), l'analyse des dépendances (pip-audit, npm audit, Dependabot), la détection de secrets (Gitleaks) et les tests de contrat d'API (Schemathesis).
