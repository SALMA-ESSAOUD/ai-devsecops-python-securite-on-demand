# Collaboration : GitHub Projects, tickets et revue

Propriétaire : P3. Pratique DevSecOps Tier 1 « collaboration ».

La sécurité se suit comme le reste du travail : chaque alerte devient un ticket typé, entre automatiquement dans le tableau de l'équipe et se ferme par une PR revue.

## 1. Cycle de vie d'une alerte de sécurité

1. **Détection** : un outil (Semgrep, Bandit, ESLint, Gitleaks, pip-audit, Dependabot, Schemathesis) ou une revue de code signale un problème.
2. **Ticket** : ouvrir *Alerte de sécurité* (`.github/ISSUE_TEMPLATE/1-alerte-securite.yml`). Le formulaire impose la source, le module, la gravité CVSS, la menace du modèle (T01 à T50) et l'impact. Une faille exploitable en production passe par le signalement privé ([SECURITY.md](../../SECURITY.md)), jamais par un ticket public.
3. **Tableau** : le workflow `projet.yml` ajoute le ticket au tableau, colonne *À trier*.
4. **Tri** (point hebdomadaire) : confirmer la gravité, attribuer le propriétaire du module (CODEOWNERS), fixer l'échéance selon [GESTION_CORRECTIFS.md](GESTION_CORRECTIFS.md).
5. **Correctif** : une branche, une PR qui suit le modèle `pull_request_template.md` (checklist de sécurité, menace concernée) et qui contient `Closes #<numéro>`.
6. **Revue** : approbation du propriétaire du code touché (CODEOWNERS) et CI verte.
7. **Fusion** : le ticket se ferme et passe en *Terminé*.

## 2. Modèles de tickets

| Modèle | Usage | Labels posés |
|---|---|---|
| Alerte de sécurité | Alerte d'un outil ou constat de revue | `securite`, `a-trier` |
| Bogue | Comportement incorrect hors sécurité | `bogue`, `a-trier` |
| Fonctionnalité | Récit utilisateur avec exigences de sécurité et scénarios d'abus | `fonctionnalite` |

Les tickets libres sont désactivés (`config.yml`) : un ticket non structuré ne peut pas être trié ni relié au modèle de menaces.

## 3. Tableau GitHub Projects

À créer une fois par un membre de l'équipe : *Projects > New project > Board*, nommé « SecOnDemand ».

**Colonnes (champ Status)** : À trier, À faire, En cours, En revue, Terminé.

**Champs personnalisés** :

| Champ | Type | Valeurs |
|---|---|---|
| Module | Sélection | P1 Authentification, P2 Paiements, P3 Catalogue et missions, P4 Infrastructure, Transverse |
| Gravité | Sélection | Critique, Haute, Moyenne, Faible |
| Menace | Texte | T01 à T50 |
| Échéance | Date | Selon la gravité |

**Vues** :

- *Tableau* : par Status, toute l'équipe ;
- *Sécurité* : filtre `label:securite`, triée par Gravité puis Échéance ;
- *Par personne* : regroupée par Module.

**Automatisation intégrée** (*Workflows* du projet) : élément fermé → Terminé ; PR fusionnée → Terminé ; élément rouvert → À faire.

**Automatisation du dépôt** (`projet.yml`) : renseigner la variable de dépôt `PROJET_URL` (adresse du tableau) et le secret `PROJET_TOKEN`. Ce secret est un jeton à granularité fine, limité au droit *Projects: read and write*, d'une durée de 90 jours. Sa rotation est inscrite dans [ROTATION_SECRETS.md](../securite/ROTATION_SECRETS.md).

## 4. Labels

À créer une fois (*Issues > Labels*), ou avec la CLI GitHub :

```bash
gh label create securite      --color B60205 --description "Alerte ou correctif de sécurité"
gh label create a-trier       --color FBCA04 --description "À trier au prochain point d'équipe"
gh label create bogue         --color D93F0B --description "Comportement incorrect"
gh label create fonctionnalite --color 0E8A16 --description "Nouvelle fonctionnalité"
gh label create dependencies  --color 0366D6 --description "Mise à jour de dépendance (Dependabot)"
```

## 5. Revue de code

- `CODEOWNERS` désigne le propriétaire de chaque module : sa revue est requise pour fusionner.
- Le modèle de PR impose une checklist de sécurité (autorisation par objet, aucun secret, tests, entrées validées, dépendances vérifiées, menace concernée).
- Protection de la branche `main` (réglage administrateur, P4) : PR obligatoire, une approbation, revue CODEOWNERS, CI verte (CI, SAST, Secrets, SCA), aucun push direct. Le hook pré-commit `no-commit-to-branch` applique la même règle sur les postes.
