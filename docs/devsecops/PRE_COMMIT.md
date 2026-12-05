# Hooks pré-commit (shift left)

Propriétaire : P3. Pratique DevSecOps Tier 1 « shift left ».

Avant chaque `git commit`, les hooks lancent sur le poste les mêmes contrôles que la CI. Un secret ou une faille est arrêté avant de quitter la machine, au lieu d'être découvert dans la pull request, ou pire, dans l'historique public.

## Contrôles lancés

| Hook | Ce qu'il bloque | Fichiers |
|---|---|---|
| gitleaks | Secret dans les changements indexés (règles de `.gitleaks.toml`) | Tous |
| detect-private-key | Clé privée (PEM, SSH) | Tous |
| check-added-large-files | Fichier de plus de 1 Mo | Tous |
| check-merge-conflict | Marqueurs de conflit oubliés | Tous |
| check-yaml / check-toml / check-json | Fichier de configuration invalide | YAML, TOML, JSON |
| no-commit-to-branch | Commit direct sur `main` (tout passe par une PR) | — |
| ruff-check | Erreurs de lint Python (même version que la CI) | `backend/` |
| bandit | Failles Python de gravité moyenne ou haute | `backend/apps`, `backend/config` |
| semgrep | Règles de sécurité du projet (`.semgrep/`) | `backend/**/*.py` |
| eslint | Règles de sécurité du front-end (`web/lint/`) | `web/src/**/*.ts(x)` |

## Installation (une fois par clone)

Prérequis : Python 3.10 ou plus, Node.js, Docker (pour le hook Semgrep).

```bash
pip install pre-commit==4.6.2
pre-commit install
cd web/lint && npm ci --ignore-scripts && cd ../..
```

Vérifier sur tout le dépôt :

```bash
pre-commit run --all-files
```

Le premier lancement télécharge les outils (quelques minutes), les suivants prennent quelques secondes.

## En cas de blocage

1. Lire le message : il indique le fichier, la ligne et la règle.
2. Corriger le code. Pour un secret détecté : le retirer, le remplacer par une variable d'environnement et, s'il a déjà été partagé, appliquer [la procédure de fuite](../securite/ROTATION_SECRETS.md#4-fuite-dun-secret).
3. En cas de faux positif, ne pas contourner le hook avec `--no-verify` : ouvrir une PR qui ajuste la règle ou l'exception, revue par P3 (CODEOWNERS). La CI relance de toute façon les mêmes contrôles.

## Mise à jour des hooks

Les révisions sont épinglées dans `.pre-commit-config.yaml`. Dependabot ne gère pas ce fichier : lancer `pre-commit autoupdate` dans une branche, vérifier `pre-commit run --all-files`, puis ouvrir une PR.
