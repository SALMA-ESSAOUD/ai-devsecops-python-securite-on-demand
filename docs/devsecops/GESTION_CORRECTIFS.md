# Gestion des correctifs (patch management)

Propriétaire : P3. Pratique DevSecOps Tier 2 « gestion des correctifs ».

Les dépendances sont épinglées à une version exacte (`requirements.txt`, `package-lock.json`, images Docker, actions par SHA). Rien ne change sans PR : Dependabot propose les mises à jour, la CI les vérifie, un membre de l'équipe les fusionne.

## 1. Ce que Dependabot surveille

Configuration : [`.github/dependabot.yml`](../../.github/dependabot.yml).

| Écosystème | Dossier | Contenu | Regroupement |
|---|---|---|---|
| pip | `backend/` | Django, DRF, cryptographie, Stripe, Groq, outils de test | Django ; sécurité et crypto ; outils de dev |
| npm | `web/` | React, React Router, Vite, TypeScript | React ; outillage |
| npm | `web/lint/` | ESLint et ses plugins (SAST) | Une seule PR |
| docker | `backend/`, `web/` | Images de base `python`, `node`, `nginx` | Une PR par image |
| docker-compose | `/` | PostgreSQL, nginx, Prometheus, Grafana | Une PR par image |
| github-actions | `/` | Actions épinglées par SHA | Une seule PR |

Non couverts : les hooks pré-commit (`pre-commit autoupdate`, voir [PRE_COMMIT.md](PRE_COMMIT.md)) et l'image Semgrep épinglée par empreinte dans `sast.yml`.

## 2. Deux flux de mise à jour

- **Mises à jour de sécurité** : ouvertes par Dependabot dès qu'une alerte (CVE, GHSA) touche une dépendance, sans attendre le créneau hebdomadaire. Elles se traitent selon les délais de la section 3.
- **Mises à jour de version** : chaque lundi à 06:00 (heure de Casablanca), regroupées pour limiter le bruit. Un délai de **3 jours** (14 jours pour une version majeure) est imposé avant de proposer une version toute neuve. Une version piégée (attaque de la chaîne d'approvisionnement) est en général retirée du registre dans ce délai.

pip-audit et npm audit (`sca.yml`, P2) détectent aussi les vulnérabilités à chaque PR. Dependabot apporte le correctif.

**Versions majeures exclues des mises à jour automatiques** (règles `ignore` de `dependabot.yml`) ; les correctifs de sécurité restent proposés :

| Dépendance | Raison | Procédure |
|---|---|---|
| Django | 5.2 est LTS (support jusqu'en avril 2028) ; les extensions doivent suivre (django-prometheus 2.5.0 refuse Django 6.1) | Branche dédiée quand toutes les dépendances sont compatibles |
| PostgreSQL | Une version majeure ne lit pas les données de la précédente | Migration planifiée avec `pg_dump` ou `pg_upgrade`, sauvegarde vérifiée |
| Node | Seules les versions LTS (paires) sont utilisées | Passage manuel à la LTS suivante |

## 3. Délais de correction

Les délais sont calculés à partir de l'ouverture de l'alerte, d'après sa gravité CVSS. Ils sont alignés sur les niveaux de [INCIDENT_RESPONSE.md](../securite/INCIDENT_RESPONSE.md).

| Gravité | Exemple | Délai de fusion | Si aucun correctif n'existe |
|---|---|---|---|
| Critique (9,0 à 10) | Exécution de code à distance dans Django | 48 heures | Mesure de contournement documentée dans l'alerte (désactiver la fonction, filtrer à nginx) |
| Haute (7,0 à 8,9) | Contournement d'authentification dans PyJWT | 7 jours | Idem, avec l'accord de deux membres |
| Moyenne (4,0 à 6,9) | Déni de service sur une entrée rare | 30 jours | Suivi dans GitHub Projects |
| Faible (moins de 4,0) | Fuite d'information mineure | Prochain créneau hebdomadaire | Suivi dans GitHub Projects |

Une alerte ignorée (« dismiss ») doit porter une justification écrite (code non atteignable, dépendance de développement seulement). Une alerte n'est jamais ignorée pour gagner du temps.

## 4. Revue d'une PR Dependabot

1. **La CI est verte** : tests (dont les tests de sécurité), Ruff, SAST, SCA et Gitleaks.
2. **Lire le changelog** : changements cassants, dépréciations, et surtout changements de comportement de sécurité (par exemple une valeur par défaut d'algorithme JWT).
3. **Version majeure** : vérifier à la main le parcours concerné (connexion, commande, dépôt et téléchargement de rapport) avant de fusionner.
4. **Fusionner rapidement** les PR vertes : une PR de dépendance qui vieillit entre en conflit avec les suivantes.
5. Le propriétaire du module touché (CODEOWNERS) approuve la PR.

## 5. Réglages du dépôt (administrateur : P4)

Dans *Settings > Code security* :

- [ ] Dependency graph : activé
- [ ] Dependabot alerts : activé
- [ ] Dependabot security updates : activé
- [ ] Grouped security updates : activé
- [ ] Code scanning : réception des rapports SARIF (Semgrep, Bandit, ESLint, Gitleaks)
