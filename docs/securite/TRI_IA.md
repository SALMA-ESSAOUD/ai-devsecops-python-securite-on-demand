# Tri des alertes de sécurité par l'IA

Propriétaire : P2 (Imane Arrach). Mis en place le 2026-12-19.

La pipeline utilise l'IA à deux endroits : **la revue du code** de chaque PR (`ai-review.yml`) et **le tri des
résultats** des outils de sécurité, décrit ici. Les outils de sécurité produisent beaucoup d'alertes, souvent
génériques. L'IA les explique dans le contexte de SecOnDemand, leur donne une priorité et signale les faux
positifs probables. Cela fait gagner du temps à la personne qui traite le rapport.

## Fonctionnement

| Étape | Où | Ce qui se passe |
| --- | --- | --- |
| 1. Rapport | `dast.yml` (ZAP baseline et authentifié), `sca.yml` (pip-audit) | L'outil produit son rapport JSON, comme avant |
| 2. Réduction | `.github/scripts/ai_triage.py` | Le script garde le nom de l'alerte, son risque, sa confiance, son CWE, ses chemins (sans hôte ni paramètres) et une description de 300 caractères au plus. 40 alertes au plus, les plus graves d'abord. |
| 3. Analyse | API Groq, modèle `qwen/qwen3.8-27b`, température 0,2 | L'IA renvoie un tableau Priorité (P1 à P4), Alerte, Pourquoi, Faux positif probable ?, Action, puis une synthèse |
| 4. Nettoyage | `ai_triage.py` | Bloc de réflexion, HTML, images et liens retirés ; 8 000 caractères au plus |
| 5. Publication | Résumé du job GitHub Actions | Les compteurs par niveau de risque, calculés par le script et non par l'IA, puis l'avis de l'IA et un avertissement « non bloquant » |

## Garde-fous

| Risque | Garde-fou |
| --- | --- |
| L'IA laisse passer une vraie faille | L'avis ne bloque et ne débloque rien. La porte de `sca.yml` reste pip-audit, les règles ZAP restent dans `.github/zap/rules.tsv`, et chaque faux positif est vérifié à la main avant d'être accepté (exemple : Z-1 et Z-9 dans `ZAP_RESULTATS.md`). |
| Fuite de données vers le fournisseur d'IA (OWASP LLM02) | Ni preuve (`evidence`), ni paramètre, ni charge d'attaque, ni requête, ni hôte ne quittent le runner. Un test vérifie qu'un jeton présent dans le rapport n'est pas envoyé. |
| Injection de prompt par le contenu du rapport (LLM01) | Les alertes sont marquées comme données non fiables, réduites et tronquées. Un chemin piégé ne peut au pire que fausser l'avis, qui n'a aucun pouvoir. |
| Chiffres inventés (LLM09) | Les compteurs sont calculés par le script. Le prompt interdit d'inventer une CVE, une version ou un chemin. |
| Sortie dangereuse (LLM05) | Liens, images et HTML retirés avant la publication. |
| Coût et disponibilité (LLM10) | 40 alertes et 1 500 jetons de réponse au plus, une requête par rapport. Clé absente (PR venant d'un fork), panne ou réponse vide : le résumé l'indique et le job continue. |

## Preuves

- Tests : `backend/tests/test_ai_triage.py` (10 tests : réduction des rapports, absence de données sensibles dans le message, nettoyage de la réponse, panne de Groq, sortie toujours à 0).
- Exécution réelle : voir le résumé des jobs de `dast.yml` et `sca.yml` dans GitHub Actions.

## Limites

- L'avis peut se tromper. Il sert à prioriser, jamais à décider.
- Le modèle est hébergé par un tiers (Groq) : seules des données réduites et non sensibles lui sont envoyées.
