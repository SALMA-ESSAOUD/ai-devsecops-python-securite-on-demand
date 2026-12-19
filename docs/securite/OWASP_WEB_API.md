# SecOnDemand face à l'OWASP Top 10 web (2025) et API (2023)

Propriétaire : P2 (Imane Arrach). Version du 2026-12-19.

Ce document relie chaque risque OWASP à la contre-mesure en place dans SecOnDemand, à la preuve qui la vérifie
(test automatisé, outil de la pipeline ou campagne manuelle) et à la menace du modèle de menaces
(`docs/threat-model/THREAT_MODEL.md`). Les risques propres au chatbot sont traités à part dans `OWASP_LLM.md`.

Légende du statut : **Couvert** (contre-mesure et preuve automatisée), **Partiel** (contre-mesure en place,
preuve incomplète ou limite connue).

## 1. OWASP Top 10 web 2025

| Risque | Contre-mesures dans SecOnDemand | Preuves | Menaces | Statut |
| --- | --- | --- | --- | --- |
| **A01 Contrôle d'accès défaillant** (SSRF compris) | Requêtes filtrées par propriétaire (`du_client`) · même 404 pour « pas à vous » et « inexistant » · permissions admin séparées · `payment_id` sur liste blanche avant tout appel à Hyperswitch | `test_securite_bola_metier.py` (17 tests) · `test_securite_autorisation.py` · `test_payments_webhook.py::test_webhook_paiement_inconnu_ignore` · campagnes Burp 4.2 et paiement | T10, T11, T25 | Couvert |
| **A02 Mauvaise configuration** | `DEBUG=False` en production · documentation d'API masquée hors debug · en-têtes nginx (CSP, X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy, COOP, CORP) · ports internes non exposés | `test_docs_api.py` · ZAP baseline et authentifié sur le staging (0 FAIL) · Checkov (IaC, Dockerfiles) · Trivy | T08, T15, T18 | Couvert |
| **A03 Chaîne d'approvisionnement logicielle** | pip-audit et npm audit bloquants · SBOM SPDX · Dependabot · actions GitHub épinglées par SHA · `CODEOWNERS` | `sca.yml` · `trivy.yml` · revue obligatoire des PR · tri des alertes pip-audit par l'IA (`TRI_IA.md`) | T16 | Couvert |
| **A04 Défaillances cryptographiques** | Rapports chiffrés et authentifiés, rotation des clés · webhook signé en HMAC-SHA512 · liens de téléchargement stockés hachés · mots de passe hachés par Django | `test_rapports.py` (chiffrement, altération détectée) · `test_rotation_cles.py` · `test_payments_signature.py` | T03, T04 | Partiel : le staging est servi en HTTP (pas de TLS sur l'IP publique) |
| **A05 Injection** | ORM Django, aucune requête SQL brute · validation stricte des entrées (périmètre, fichiers, JSON) · rendu React échappé · contrôle des réponses du chatbot | `test_api_catalogue_commandes.py::test_perimetre_malveillant_refuse` · `test_rapports.py::test_fichier_dangereux_refuse` · Semgrep, Bandit · ZAP authentifié (scan actif) · `OWASP_LLM.md` | T18 | Couvert |
| **A06 Conception non sécurisée** | Modèle de menaces STRIDE (T01 à T27) · montant lu dans la commande, jamais chez le client · paiement relu par l'API avant livraison · quotas de commandes · anti-fraude par compte | `test_payments_webhook.py::test_montant_envoye_par_le_client_ignore` · `test_payments_antifraude.py` · `test_api_catalogue_commandes.py::test_quota_commandes_en_attente` · `TRACEABILITY.md` | T19, T20, T23 | Couvert |
| **A07 Authentification défaillante** | Politique de mots de passe · limitation des connexions · verrouillage après 5 échecs · MFA (obligatoire pour les admins) · JWT de 15 min, rotation et révocation du refresh · compte désactivé refusé immédiatement | `test_auth.py` · `test_auth_mfa_verrouillage.py` · `test_mfa.py` · `test_reinitialisation.py` · `test_payments_remboursement.py::test_admin_desactive_ne_peut_plus_rembourser` | T01, T02, T12, T14, T25, T27 | Couvert |
| **A08 Intégrité des logiciels et des données** | Webhook : signature, anti-rejeu par `event_id`, relecture par l'API · rapports : intégrité vérifiée à chaque lecture · pipeline : actions épinglées, revue de code | `test_payments_webhook.py::test_webhook_rejeu` · `test_rapports.py::test_alteration_detectee` · `test_parcours_complet.py` | T04, T13, T19 | Couvert |
| **A09 Journalisation et alertes** | Journal d'audit (paiements, remboursements, refus anti-fraude) · journaux JSON avec données sensibles masquées · métriques Prometheus et alertes Grafana (anomalie de paiement) · procédure d'incident | `test_audit.py` · `test_supervision.py` · `INCIDENT_RESPONSE.md` · `INCIDENT_SCENARIO_4.3.md` | T06, T07, T17 | Couvert |
| **A10 Mauvaise gestion des situations exceptionnelles** | Gestionnaire d'exceptions neutre (pas de trace technique) · panne de Hyperswitch : 503 et renvoi du webhook · configuration de chiffrement invalide : échec fermé · panne de Groq : le chatbot et le tri IA dégradent proprement | `test_health.py` · `test_payments_webhook.py::test_webhook_api_injoignable_renvoie_503_et_pourra_etre_rejoue` · `test_rapports.py::test_configuration_invalide_echoue_ferme` · `test_ai_triage.py` | T08, T24 | Couvert |

## 2. OWASP API Security Top 10 2023

| Risque | Contre-mesures dans SecOnDemand | Preuves | Statut |
| --- | --- | --- | --- |
| **API1 BOLA** (accès à l'objet d'un autre) | Requêtes filtrées par propriétaire, identifiants UUID, même réponse pour un objet inexistant | `test_securite_bola_metier.py` · Burp (campagne 4.2) | Couvert |
| **API2 Authentification défaillante** | Voir A07 | `test_auth_mfa_verrouillage.py` | Couvert |
| **API3 Autorisation au niveau des propriétés** | Champs protégés refusés à l'écriture (prix, état, rôle) · champs internes absents des réponses | `test_securite_bola_metier.py::test_champs_proteges_refuses_a_la_creation` · `test_api_catalogue_commandes.py::test_affectation_massive_refusee` · `test_securite_autorisation.py::test_client_ne_peut_pas_modifier_son_role` | Couvert |
| **API4 Consommation de ressources sans limite** | Limites de débit (anonyme, utilisateur, connexion, chatbot) · pagination · taille des fichiers limitée · quota de commandes en attente | `test_api_catalogue_commandes.py::test_limitation_de_debit_creation` · `test_rapports.py::test_fichier_trop_volumineux_refuse` · `test_chatbot.py` | Couvert |
| **API5 Autorisation au niveau des fonctions** | Fonctions admin refusées aux clients, espace client refusé aux admins | `test_securite_bola_metier.py::test_client_refuse_sur_toutes_les_fonctions_admin` · `test_admin_refuse_sur_l_espace_client` | Couvert |
| **API6 Accès sans limite aux flux métier sensibles** | Anti-fraude du paiement par compte · verrou contre le double remboursement · lien de rapport à usage unique · quota de commandes | `test_payments_antifraude.py` · `test_payments_remboursement.py::test_double_remboursement_refuse` · `test_rapports.py::test_lien_a_usage_unique` | Couvert |
| **API7 SSRF** | Aucune URL fournie par l'utilisateur n'est appelée · `payment_id` sur liste blanche avant l'appel à Hyperswitch | `test_payments_webhook.py::test_webhook_paiement_inconnu_ignore` (cas `../refunds`) | Couvert |
| **API8 Mauvaise configuration** | Voir A02 · contrats d'API vérifiés | Schemathesis (`schemathesis.yml`) · ZAP | Couvert |
| **API9 Inventaire des API** | Schéma OpenAPI généré par drf-spectacular · documentation masquée en production · contrats testés à chaque PR | `test_docs_api.py` · Schemathesis | Couvert |
| **API10 Consommation non sûre d'API tierces** | Réponses de Hyperswitch revalidées (montant, devise, UUID de commande) · réponses de Groq filtrées avant affichage | `test_payments_webhook.py` (montant ou devise différents) · `test_chatbot.py` · `test_ai_triage.py` | Couvert |

## 3. Limites connues

- **TLS sur le staging** : la VM est servie en HTTP sur une IP publique, sans nom de domaine ni certificat. En
  production, HTTPS et HSTS sont requis (responsabilité P4).
- **Rotation du refresh token** : configurée (`ROTATE_REFRESH_TOKENS`, `BLACKLIST_AFTER_ROTATION`), mais aucun test
  ne vérifie encore qu'un ancien refresh token est refusé (T02 et T14 restent « Partiel »).
- **Tests manuels** : les campagnes Burp (`BURP_RAPPORT.md`) et les TP Hyperswitch complètent les tests
  automatisés, mais ne sont pas rejoués à chaque PR.
