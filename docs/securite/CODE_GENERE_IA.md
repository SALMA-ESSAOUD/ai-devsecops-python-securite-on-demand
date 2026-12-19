# Sécurité du code généré ou assisté par l'IA — SecOnDemand

Propriétaire : P2 (Imane Arrach). Réponse à la section 7 des consignes du projet. Mis à jour le 2026-12-19.

L'équipe utilise des assistants d'IA pour écrire du code, des tests et de la documentation. La règle est simple :
**un code assisté par l'IA est traité comme le code d'un contributeur externe**. Il passe par les mêmes contrôles
automatiques et par la même revue humaine, et son auteur doit pouvoir l'expliquer.

## 1. Risques identifiés

| Risque | Exemple concret | Contrôle qui l'arrête |
| --- | --- | --- |
| Faille classique reproduite (injection, contrôle d'accès oublié, `AllowAny`) | Vue DRF sans filtre par propriétaire (BOLA) | Semgrep (règles du projet), Bandit, tests BOLA, revue CODEOWNERS |
| API ou paramètre inventé (« hallucination ») | Nom de classe d'une bibliothèque qui n'existe pas dans la version installée | Tests et build en CI, échec à l'import |
| Dépendance inventée, obsolète ou vulnérable (« slopsquatting ») | Paquet au nom plausible mais inexistant, ou version ancienne avec CVE | pip-audit et npm audit bloquants (`sca.yml`), Trivy, Dependabot, versions épinglées |
| Secret écrit en dur ou copié dans un exemple | Clé de test, `whsec_…` dans un test | Gitleaks (pré-commit et `secrets.yml`), `detect-private-key` |
| Logique métier fausse mais plausible | Montant pris dans la requête du client au lieu de la commande | Tests métier, campagnes Burp, revue humaine |
| Concurrence ou transaction oubliée | Numérotation de reçus ou remboursement non protégés contre deux requêtes simultanées | Tests de concurrence, revue |
| Configuration CI dangereuse | `pull_request_target`, permissions larges, action non épinglée | Revue P4 (CODEOWNERS sur `.github/`), Checkov |
| Fuite de données vers l'outil d'IA | Coller un `.env`, un jeton ou des données client dans un assistant | Règles de la section 3 |

## 2. Comment le code assisté est vérifié

Chaque modification suit le même chemin, qu'elle vienne d'une personne ou d'un assistant :

1. **Sur le poste** : hooks pré-commit (Gitleaks, clés privées, ruff, fichiers de configuration valides), voir `docs/devsecops/PRE_COMMIT.md`.
2. **Relecture par l'auteur** : il relit chaque ligne et doit pouvoir expliquer ce qu'elle fait. Un code qu'on ne sait pas expliquer n'est pas poussé.
3. **Pipeline sur la PR** : lint et tests (`ci.yml`), SAST (`sast.yml` : Semgrep, Bandit, ESLint), SCA et SBOM (`sca.yml`), secrets (`secrets.yml`), conteneurs (`trivy.yml`), IaC (`checkov.yml`), contrats d'API (`schemathesis.yml`).
4. **Revue par IA** (`ai-review.yml`) : un second avis sur le diff, centré sur la sécurité. Il ne bloque rien : il signale.
5. **Revue humaine obligatoire** : le propriétaire du dossier touché (`.github/CODEOWNERS`) approuve la PR.
6. **Après fusion** : DAST ZAP sur le staging (`dast.yml`) et campagnes de tests manuels (Burp), voir `ZAP_RESULTATS.md` et `BURP_RAPPORT.md`.

### Exemples tirés de l'historique du dépôt

Ces corrections montrent la chaîne en action. Ce sont des erreurs typiques de code écrit vite, avec ou sans assistant, attrapées avant ou juste après la fusion.

| Commit | Problème | Détecté par |
| --- | --- | --- |
| `fix(openapi): renommer SpectacularSwaggerUIView en SpectacularSwaggerView (0.28.0)` | Nom de classe qui n'existe pas dans la version installée | Échec des tests en CI |
| `fix(recus): race-safe receipt numbering` | Deux reçus pouvaient recevoir le même numéro | Revue de code |
| `fix(dast): correct Bearer space and pass JWT via env var (review findings)` | Jeton mal formé et passé en clair dans la commande | Revue IA et revue humaine |
| `fix(ci): mask JWT token in logs` | Jeton visible dans les journaux de la pipeline | Revue |
| `fix(securite): masquer les erreurs Stripe/Groq, vérifier le montant du webhook` | Détail d'erreur renvoyé au client, montant non revérifié | Revue de sécurité P2 |
| `fix(paiement): corriger les points de la campagne Burp paiement` | Messages 404 trop précis, remboursement non relu par l'API | Campagne Burp |

## 3. Règles d'usage des assistants d'IA

- **Ne jamais donner à un assistant** : mot de passe, clé privée, jeton, clé API (Hyperswitch, Groq, AWS), fichier `.env`, identifiant cloud, donnée bancaire ou donnée client réelle. Les exemples utilisent des valeurs fictives (`exemple-fictif.com`, cartes de test Hyperswitch).
- **Vérifier toute dépendance proposée** : le paquet existe, il est maintenu, sa licence convient, pip-audit ou npm audit ne signale rien. On l'ajoute avec une version épinglée.
- **Vérifier toute API proposée** dans la documentation officielle de la version installée.
- **Appliquer les règles de codage sécurisé du projet** : refus par défaut des permissions DRF, filtrage par propriétaire, validation par serializer, montants lus côté serveur, secrets en variables d'environnement, erreurs neutres pour le client.
- **Ajouter un test** pour tout comportement de sécurité généré (contrôle d'accès, validation, signature).
- **Ne pas mentionner l'outil dans les commits** : l'auteur du commit est la personne qui a vérifié le code et qui en répond.

## 4. Limites

- La revue par IA peut se tromper ou être manipulée par une instruction cachée dans le diff (voir `OWASP_LLM.md`, LLM01). C'est pourquoi elle reste un avis : seuls les outils déterministes et la revue humaine bloquent une fusion.
- Les outils SAST ne voient pas les erreurs de logique métier. Celles-ci sont couvertes par les tests métier et les campagnes Burp.
