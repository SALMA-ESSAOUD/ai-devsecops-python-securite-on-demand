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
| T01       | Brute-force authentification             | Limitation des connexions · verrouillage après 5 échecs        | `test_auth.py::test_connexion_rate_limit` · `test_auth_mfa_verrouillage.py::test_verrouillage_apres_cinq_echecs_meme_avec_bon_mot_de_passe` | Couvert  |
| T02       | Vol de token JWT                         | Durée de vie 15 min · rotation et révocation des refresh tokens | `test_menaces_automatisees.py::test_t02_t14_ancien_refresh_refuse_apres_rotation` · `test_t02_refresh_refuse_apres_deconnexion` | Couvert  |
| T03       | Falsification du contenu JWT             | `SECRET_KEY` depuis env, obligatoire en production             | `test_auth.py` (vérification HS256)                                                 | Couvert  |
| T04       | Rejeu ou falsification d'un webhook      | `ProcessedPaymentEvent` unique par `event_id` · HMAC-SHA512    | `test_payments_models.py::test_record_payment_event_doublon_retourne_false` · `test_payments_webhook.py::test_webhook_rejeu` · `test_payments_webhook.py::test_faux_webhook_mauvaise_cle_refuse` · `test_payments_signature.py` | Couvert  |
| T05       | Falsification du champ `status` commande | Champs d'état en lecture seule, refusés à l'écriture           | `test_securite_bola_metier.py::test_champs_proteges_refuses_a_la_creation`         | Couvert  |
| T06       | Absence de traçabilité audit             | Journal d'audit (module audit), lecture réservée aux admins    | `test_audit.py` · `test_supervision.py::test_webhook_signature_invalide_journalisee` | Couvert  |
| T07       | Données sensibles dans les logs          | Gestionnaire d'exceptions sécurisé · pas de sérialisation sensible | `test_auth.py::test_no_password_in_response` · `test_supervision.py::test_message_masque` · `test_supervision.py::test_champs_extra_sensibles_masques` | Couvert  |
| T08       | Fuite d'informations techniques          | `DEBUG=False` en production · `secure_exception_handler`       | `test_health.py` (réponse sans stack trace)                                         | Couvert  |
| T09       | Falsification `status`/`amount_cents`    | Prix et état calculés côté serveur, champs refusés             | `test_securite_bola_metier.py::test_commande_creee_pour_soi_au_prix_serveur` · `test_api_catalogue_commandes.py::test_affectation_massive_refusee` | Couvert  |
| T10       | Escalade de privilège client → admin     | Permissions admin séparées · rôle non modifiable par le client | `test_securite_bola_metier.py::test_client_refuse_sur_toutes_les_fonctions_admin` · `test_securite_autorisation.py::test_client_ne_peut_pas_modifier_son_role` | Couvert  |
| T11       | BOLA — accès aux objets d'un autre client | Requêtes filtrées par propriétaire · UUID · même 404           | `test_securite_bola_metier.py` (17 tests)                                           | Couvert  |
| T12       | DoS sur l'endpoint d'authentification    | `AnonRateThrottle` · `LoginRateThrottle`                       | `test_auth.py::test_connexion_rate_limit`                                           | Couvert  |
| T13       | Flood de webhooks invalides              | Vérification de signature avant tout traitement · limite propre au webhook (300/min par IP) | `test_payments_signature.py::test_signature_falsifiee_rejetee` · `test_menaces_automatisees.py::test_t13_flood_webhooks_mal_signes_sans_lecture_ni_appel_api` · `test_t13_flood_finit_par_etre_limite` · `test_t13_webhook_pas_bloque_par_la_limite_anonyme_globale` | Couvert  |
| T14       | Fixation de session                      | Rotation des refresh tokens · blacklist                        | `test_menaces_automatisees.py::test_t02_t14_ancien_refresh_refuse_apres_rotation` | Couvert  |
| T15       | Accès direct à la base de données        | PostgreSQL sans port exposé · réseau Docker isolé              | Vérification infrastructure (non automatisée)                                       | Couvert  |
| T16       | Compromission du pipeline CI             | Actions GitHub épinglées par SHA 40 caractères                 | Revue `CODEOWNERS` obligatoire                                                      | Couvert  |
| T17       | Falsification `price_override`           | Champ exclu du serializer client, recalcul serveur             | `test_securite_bola_metier.py::test_commande_creee_pour_soi_au_prix_serveur`       | Couvert  |
| T18       | Script injecté dans la page de paiement  | Iframe du SDK · CSP nginx                                      | `tests-navigateur/test_t18_csp_paiement.py::test_t18_script_injecte_bloque_par_la_csp` (Chromium, CSP lue dans `nginx.conf.template`) · `::test_t18_csp_du_front_sans_affaiblissement` | Couvert  |
| T19       | Faux webhook avec clé de signature volée | Relecture du paiement par l'API avant livraison                | `test_payments_webhook.py::test_webhook_signe_mais_non_confirme_par_api` · `test_parcours_complet.py::test_webhook_signe_avec_montant_falsifie_refuse` | Couvert  |
| T20       | Montant imposé par le client             | Montant et devise lus dans la commande                         | `test_payments_webhook.py::test_montant_envoye_par_le_client_ignore`                | Couvert  |
| T21       | Vol de la clé API Hyperswitch            | Clé côté serveur seulement, erreurs neutres                    | `test_payments_webhook.py::test_creation_paiement_service_indisponible` · Gitleaks  | Couvert  |
| T22       | Remboursement non autorisé ou double     | Admin seulement · verrou · OneToOne · audit                    | `test_payments_remboursement.py::test_double_remboursement_refuse` · `test_client_ne_peut_pas_rembourser` · `test_anonyme_ne_peut_pas_rembourser` | Couvert  |
| T23       | Test de cartes par un robot              | Hyperswitch (carte + IP) · anti-fraude par compte (`antifraude.py`) | `test_payments_antifraude.py::test_limite_de_tentatives_par_heure` · `test_blocage_apres_echecs_repetes` · manuel : TP2 partie 8 | Couvert  |
| T24       | Panne du processeur ou de l'API          | 503 au webhook (renvoi) · routage Hyperswitch                  | `test_payments_webhook.py::test_creation_paiement_service_indisponible` · `test_payments_webhook.py::test_webhook_api_injoignable_renvoie_503_et_pourra_etre_rejoue` · `test_payments_remboursement.py::test_panne_hyperswitch_puis_nouvel_essai` | Partiel  |
| T25       | Vol d'un compte administrateur           | Pas d'admin par inscription · audit · MFA obligatoire pour les admins, exigée par l'API sur toute fonction d'administration (`EstAdministrateur`) | `test_auth_mfa_verrouillage.py::test_admin_sans_mfa_refuse_sur_toute_fonction_admin` · `test_admin_sans_mfa_garde_l_acces_a_la_configuration_mfa` · `test_admin_sans_mfa_doit_le_configurer` · `test_mfa_admin_meme_parcours` · `test_payments_remboursement.py::test_client_ne_peut_pas_rembourser` | Couvert  |
| T26       | Vol d'un compte du Control Center        | Port 9000 non exposé · SSO OIDC + MFA chez l'IdP (TP3)         | Manuel : TP3 parties 3.4 (employé non invité refusé) et 3.6 (MFA Keycloak)          | Partiel  |
| T27       | Accès conservé après un départ           | `is_active = False` : jeton d'accès et refresh refusés         | `test_payments_remboursement.py::test_admin_desactive_ne_peut_plus_rembourser` · `test_api_missions_admin.py::test_admin_desactive_refuse` · `test_menaces_automatisees.py::test_t27_compte_desactive_perd_jeton_acces_et_refresh` | Couvert  |
