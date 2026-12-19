# Matrice de traçabilité — Menaces, exigences, tests

## Convention de statut

| Statut   | Signification                                                                       |
|----------|-------------------------------------------------------------------------------------|
| Couvert  | Test automatisé existant et passant en CI.                                          |
| Partiel  | Contre-mesure implémentée mais test incomplet ou à venir dans une prochaine tâche. |
| Planifié | Contre-mesure et test prévus dans une tâche future (module non encore implémenté). |

---

## Matrice

| ID menace | Description courte                       | Exigence                                                        | Test(s) associé(s)                                                                   | Statut   |
|-----------|------------------------------------------|-----------------------------------------------------------------|--------------------------------------------------------------------------------------|----------|
| T01       | Brute-force authentification             | Rate-limiting 5 tentatives / 15 min                             | `test_auth.py::test_login_rate_limit` (à compléter)                                 | Partiel  |
| T02       | Vol de token JWT                         | Durée de vie 15 min · rotation des refresh tokens              | `test_auth.py::test_token_rotation` (à compléter)                                   | Partiel  |
| T03       | Falsification du contenu JWT             | `SECRET_KEY` depuis env, obligatoire en production             | `test_auth.py` (vérification HS256)                                                 | Couvert  |
| T04       | Rejeu ou falsification d'un webhook      | `ProcessedPaymentEvent` unique par `event_id` · HMAC-SHA512    | `test_payments_models.py::test_record_payment_event_doublon_retourne_false` · `test_payments_webhook.py::test_webhook_rejeu` · `test_payments_webhook.py::test_faux_webhook_mauvaise_cle_refuse` · `test_payments_signature.py` | Couvert  |
| T05       | Falsification du champ `status` commande | Champ `status` en lecture seule dans les serializers           | `test_payments_models.py` (à compléter en 2.3)                                      | Partiel  |
| T06       | Absence de traçabilité audit             | Journal d'audit immuable (module audit)                        | À implémenter (tâche audit)                                                         | Planifié |
| T07       | Données sensibles dans les logs          | Gestionnaire d'exceptions sécurisé · pas de sérialisation sensible | `test_auth.py::test_no_password_in_response`                                     | Couvert  |
| T08       | Fuite d'informations techniques          | `DEBUG=False` en production · `secure_exception_handler`       | `test_health.py` (réponse sans stack trace)                                         | Couvert  |
| T09       | Falsification `status`/`amount_cents`    | Champs `read_only` dans les serializers DRF, validation modèle | `test_payments_models.py` (à compléter en 2.3)                                      | Partiel  |
| T10       | Escalade de privilège client → admin     | `IsAdminUser` sur endpoints admin                              | À implémenter (tâche orders)                                                        | Planifié |
| T11       | BOLA — accès aux objets d'un autre client | Querysets filtrés par `owner=request.user` · UUID              | À implémenter (tâche orders)                                                        | Planifié |
| T12       | DoS sur l'endpoint d'authentification    | `AnonRateThrottle` · `LoginRateThrottle`                       | `test_auth.py::test_login_rate_limit` (à compléter)                                 | Partiel  |
| T13       | Flood de webhooks invalides              | Vérification de signature avant tout traitement                | `test_payments_signature.py::test_signature_falsifiee_rejetee` · `test_payments_webhook.py::test_webhook_sans_signature_refuse` | Couvert  |
| T14       | Fixation de session                      | Rotation des refresh tokens · blacklist                        | `test_auth.py::test_refresh_rotation` (à compléter)                                 | Partiel  |
| T15       | Accès direct à la base de données        | PostgreSQL sans port exposé · réseau Docker isolé              | Vérification infrastructure (non automatisée)                                       | Couvert  |
| T16       | Compromission du pipeline CI             | Actions GitHub épinglées par SHA 40 caractères                 | Revue `CODEOWNERS` obligatoire                                                      | Couvert  |
| T17       | Falsification `price_override`           | Champ exclu du serializer client, recalcul serveur             | `test_payments_models.py` (à compléter en 2.3)                                      | Planifié |
| T18       | Script injecté dans la page de paiement  | Iframe du SDK · CSP nginx                                      | Manuel : TP2 partie 4 (script bloqué par la CSP, console du navigateur)             | Partiel  |
| T19       | Faux webhook avec clé de signature volée | Relecture du paiement par l'API avant livraison                | `test_payments_webhook.py::test_webhook_signe_mais_non_confirme_par_api` · `test_parcours_complet.py::test_webhook_signe_avec_montant_falsifie_refuse` | Couvert  |
| T20       | Montant imposé par le client             | Montant et devise lus dans la commande                         | `test_payments_webhook.py::test_montant_envoye_par_le_client_ignore`                | Couvert  |
| T21       | Vol de la clé API Hyperswitch            | Clé côté serveur seulement, erreurs neutres                    | `test_payments_webhook.py::test_creation_paiement_service_indisponible` · Gitleaks  | Couvert  |
| T22       | Remboursement non autorisé ou double     | Admin seulement · verrou · OneToOne · audit                    | `test_payments_remboursement.py::test_double_remboursement_refuse` · `test_client_ne_peut_pas_rembourser` · `test_anonyme_ne_peut_pas_rembourser` | Couvert  |
| T23       | Test de cartes par un robot              | Hyperswitch (carte + IP) · anti-fraude par compte (`antifraude.py`) | `test_payments_antifraude.py::test_limite_de_tentatives_par_heure` · `test_blocage_apres_echecs_repetes` · manuel : TP2 partie 8 | Couvert  |
| T24       | Panne du processeur ou de l'API          | 503 au webhook (renvoi) · routage Hyperswitch                  | `test_payments_webhook.py::test_webhook_api_injoignable_renvoie_503_et_pourra_etre_rejoue` · `test_payments_remboursement.py::test_panne_hyperswitch_puis_nouvel_essai` | Partiel  |
| T25       | Vol d'un compte administrateur           | Pas d'admin par inscription · audit · MFA à la connexion (PR 48) | `test_payments_remboursement.py::test_client_ne_peut_pas_rembourser` · test 23 de la campagne Burp (à rejouer après la PR 48) | Partiel  |
| T26       | Vol d'un compte du Control Center        | Port 9000 non exposé · SSO OIDC + MFA chez l'IdP (TP3)         | Manuel : TP3 parties 3.4 (employé non invité refusé) et 3.6 (MFA Keycloak)          | Partiel  |
| T27       | Accès conservé après un départ           | `is_active = False` : jeton d'accès et refresh refusés         | `test_payments_remboursement.py::test_admin_desactive_ne_peut_plus_rembourser` · `test_api_missions_admin.py::test_admin_desactive_refuse` | Couvert  |
