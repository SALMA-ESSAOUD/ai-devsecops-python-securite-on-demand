# Rapport technique final : partie P2 (paiement, modélisation des menaces, tests dynamiques, IA)

Autrice : Imane Arrach (P2). Version du 2026-12-19. Section à intégrer au rapport technique final de l'équipe.

## 1. Périmètre

| Domaine | Livrables principaux |
| --- | --- |
| Paiement | `backend/apps/payments/` : paiement par l'orchestrateur Hyperswitch, webhook, reçus, remboursement, anti-fraude |
| Modélisation des menaces | `docs/threat-model/THREAT_MODEL.md` (STRIDE, T01 à T27), `TRACEABILITY.md` |
| Tests dynamiques | `dast.yml` (ZAP), campagnes Burp (`BURP_RAPPORT.md`), `ZAP_RESULTATS.md` |
| Dépendances | `sca.yml` (pip-audit, npm audit, SBOM) |
| IA | Revue de code (`ai-review.yml`), tri des alertes (`TRI_IA.md`), chatbot (`OWASP_LLM.md`), code généré par IA (`CODE_GENERE_IA.md`) |
| Correspondance OWASP | `OWASP_WEB_API.md` (Top 10 web 2025, API 2023), `OWASP_LLM.md` (LLM 2025) |

## 2. Modélisation des menaces

Le modèle STRIDE couvre 27 menaces, du vol de jeton (T02) au compte d'un employé parti (T27). Chaque menace est reliée
à une contre-mesure et à un test dans `TRACEABILITY.md`. Au 2026-12-19, **22 menaces sont couvertes par un test
automatisé**. Les autres sont partielles, avec la limite écrite (par exemple : le staging n'a pas de TLS, et la
révocation de l'ancien refresh token n'est pas encore testée).

Le modèle a suivi le projet : version 0.2 pour le passage de Stripe à Hyperswitch (T18 à T24), version 0.3 pour les
comptes d'employés inspirés du TP3 (T25 à T27), version 0.4 pour aligner les statuts sur les tests réellement en place.

## 3. Paiement sécurisé

Le numéro de carte ne passe jamais par SecOnDemand : il est saisi dans l'iframe du SDK Hyperswitch. Le périmètre
PCI DSS est ainsi réduit (SAQ A).

| Contrôle | Menace | Preuve |
| --- | --- | --- |
| Montant et devise lus dans la commande, jamais dans la requête du client | T20 | `test_montant_envoye_par_le_client_ignore` |
| Webhook signé en HMAC-SHA512, vérifié sur le corps brut | T04, T13 | `test_payments_signature.py` |
| Paiement relu par l'API Hyperswitch avant toute livraison | T19 | `test_webhook_signe_mais_non_confirme_par_api` |
| Anti-rejeu par `event_id` | T04 | `test_webhook_rejeu` |
| Remboursement réservé aux admins, verrou contre le double remboursement | T22 | `test_double_remboursement_refuse` |
| Blocage des cartes testées (Hyperswitch) et anti-fraude par compte client | T23 | `test_payments_antifraude.py` |
| Panne de Hyperswitch : 503, le webhook est renvoyé plus tard | T24 | `test_webhook_api_injoignable_renvoie_503_et_pourra_etre_rejoue` |

L'anti-fraude ajoutée en dernier complète Hyperswitch, qui bloque une carte depuis une même IP. Elle suit le compte :
au plus 10 paiements par heure, et blocage de 24 h après 5 paiements refusés. Le client reçoit une erreur 429 au
message neutre, et le refus est journalisé et compté dans Prometheus.

## 4. Tests dynamiques

### 4.1 ZAP dans la pipeline

`dast.yml` lance deux scans sur le staging : un scan de base et un scan authentifié, avec un compte de test.

![Run du workflow DAST sur le staging](captures/dast-zap-staging-run.png)

| Scan sur le staging | FAIL | WARN | PASS |
| --- | --- | --- | --- |
| Base, après les correctifs nginx de P4 | 0 | 4 | 66 |
| Authentifié, après les correctifs nginx de P4 | 0 | 2 | 141 |

Les alertes restantes sont des informations ou des choix assumés. Le COEP `unsafe-none` est nécessaire à l'iframe
de paiement, et « Bypassing 403 » est un faux positif vérifié à la main (détail dans `ZAP_RESULTATS.md`).

### 4.2 Burp Suite

Deux campagnes ont été menées. La campagne 4.2 compte 22 tests (BOLA, escalade, montant, état, authentification).
La campagne paiement compte 34 contrôles, et tous sont conformes. Elles ont trouvé 8 vulnérabilités ; celles qui
restent ouvertes sont suivies dans `BURP_RAPPORT.md`.

| Test 16 : corps du webhook modifié, refusé (400) | Test 41 : deux remboursements simultanés (201 puis 409) |
| --- | --- |
| ![Test 16](campagne-paiement/captures/test16-webhook-corps-modifie.jpg) | ![Test 41](campagne-paiement/captures/test41-reponse-409.jpg) |
| **Test 30 : faux webhook signé, ignoré** | **Test 45 : 4e essai de carte bloqué par Hyperswitch** |
| ![Test 30](campagne-paiement/captures/test30-faux-webhook-ignore.jpg) | ![Test 45](campagne-paiement/captures/test45-reponse-IR_16.jpg) |

## 5. Intelligence artificielle

### 5.1 Revue de code à chaque PR

`ai-review.yml` envoie le diff au modèle `qwen/qwen3.8-27b` (Groq) et publie un commentaire sur la PR. L'avis reste
indicatif : sur la PR 102, il signalait un risque de BOLA qui, après vérification, ne s'appliquait pas (la fonction
visée ne sert qu'à journaliser).

![Revue IA sur la PR 102](captures/pr102-revue-ia.png)

### 5.2 Tri des alertes de sécurité

Après chaque scan ZAP et chaque audit pip-audit, l'IA classe les alertes de P1 à P4 et signale les faux positifs
probables. Les données sensibles (preuves, paramètres, hôte) ne quittent jamais le runner, et l'avis ne bloque rien.

![Tri des alertes ZAP par l'IA](captures/tri-ia-zap-staging.png)

*Mise en page reconstituée à partir du journal du job : GitHub n'affiche le résumé qu'aux personnes connectées.*

Comparé à l'analyse manuelle, le tri a bien repéré le faux positif « Bypassing 403 », mais il a conseillé un COEP
`require-corp` qui casserait le paiement. C'est pourquoi l'IA aide à prioriser, mais ne décide jamais.

### 5.3 Chatbot

Le chatbot est protégé en entrée et en sortie (canari, phrases du prompt, liens et images, secrets). Après 5 refus
en une heure, l'utilisateur est bloqué (429). La correspondance avec l'OWASP LLM Top 10 2025 est dans `OWASP_LLM.md`.

![PR 95 : contrôle des réponses du chatbot](captures/pr95-chatbot.png)

## 6. Pipeline et vérifications

Chaque PR passe 21 vérifications, et une PR ne peut être fusionnée qu'après la revue du propriétaire du code
(`CODEOWNERS`).

![Vérifications de la PR 102](captures/pr102-verifications.png)

![Workflows de sécurité du dépôt](captures/github-actions-workflows.png)

## 7. Limites et suites

- Le staging est servi en HTTP, sans certificat : HTTPS et HSTS sont requis en production (P4).
- La révocation de l'ancien refresh token est configurée, mais n'a pas encore de test dédié (T02, T14).
- Les campagnes Burp sont manuelles : il faut les rejouer avant chaque mise en production.
- Les avis de l'IA (revue et tri) peuvent se tromper : ils servent à prioriser, jamais à décider.
