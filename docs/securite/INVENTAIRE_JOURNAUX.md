# Inventaire des journaux

Ce document décrit ce que SecOnDemand journalise à chaque couche, sous quel
format, où, qui peut le lire et combien de temps. Il répond à l'exigence
ASVS 5.0 V16.1.1 (voir [ASVS.md](ASVS.md)). Toute nouvelle sortie de journal
doit être ajoutée ici (V16.2.3).

## Vue d'ensemble

| Couche | Ce qui est journalisé | Format | Stockage | Accès | Conservation |
|---|---|---|---|---|---|
| **Journal d'audit** (backend) | événements de sécurité et métier (liste ci-dessous) : qui, quoi, cible, résultat, IP, date | ligne en base (`audit_auditlog`) | Postgres | admins seulement, avec MFA (`GET /api/audit/`, permission `IsAdmin`) | 90 jours (`manage.py purger_journal_audit`, à lancer chaque jour) |
| **Journaux applicatifs** (Django, gunicorn) | erreurs, pannes de Hyperswitch et de Groq, refus du chatbot, webhooks rejetés | JSON, une ligne par événement (`JsonFormatter`) | sortie standard du conteneur `backend`, collectée par Docker | accès à l'hôte (P4) | rotation de Docker sur l'hôte |
| **gunicorn (accès)** | une ligne par requête reçue par le backend (`--access-logfile -`) | format texte par défaut de gunicorn | sortie standard du conteneur `backend` | accès à l'hôte (P4) | rotation de Docker sur l'hôte |
| **nginx** | requêtes HTTP (accès) et erreurs | format par défaut de l'image nginx | sortie standard du conteneur `nginx` | accès à l'hôte (P4) | rotation de Docker sur l'hôte |
| **Métriques** | compteurs de connexions, refus, paiements, erreurs 5xx, latence | Prometheus | conteneur `prometheus` (scrape `backend:8000/metrics` toutes les 15 s) | Grafana, authentifié | rétention par défaut de Prometheus (15 jours) |
| **Alertes** | 6 règles Grafana : bourrage d'identifiants (T01), compte verrouillé, pic de refus BOLA (T11), erreurs 5xx, anomalie de paiement (T04), backend injoignable | règles Grafana (`infra/grafana/alerting/alertes.yml`) | Grafana, et e-mail si le `.env` le règle (`notifications.yml`) | équipe | - |
| **CI** | résultats SAST, SCA, DAST, secrets | SARIF, rapports d'artefacts | GitHub Actions, onglet Security | membres du dépôt | 90 jours (artefacts GitHub) |

`/metrics` n'est pas exposé publiquement : nginx ne relaie que `/api/` et le
front.

## Événements du journal d'audit

Définis dans `backend/apps/audit/models.py` (`ActionType`), écrits par
`log_action` (`backend/apps/audit/utils.py`) :

| Domaine | Événements | Résultat |
|---|---|---|
| Comptes | inscription, connexion, échec de connexion, déconnexion, réinitialisation du mot de passe | succès / échec |
| Commandes | commande créée, changement d'état (et refus de transition non autorisée) | succès / échec |
| Paiements | paiement initié, paiement confirmé, échec de paiement (dont refus anti-fraude), remboursement | succès / échec |
| Rapports | rapport déposé, rapport téléchargé | succès / échec |
| Administration | catalogue modifié | succès |

Chaque ligne porte : `created_at` (UTC), `actor` (utilisateur ou vide pour un
anonyme), `action`, `target_type` + `target_id`, `ip_address` (IP réelle
derrière nginx, voir `get_client_ip`), `result` et un `detail` court sans
donnée sensible.

## Règles communes

- **Heure** : `TIME_ZONE = "UTC"` partout ; les dates JSON portent le décalage
  `+00:00` (V16.2.2).
- **Données sensibles** : le filtre `FiltreDonneesSensibles`
  (`backend/apps/audit/journalisation.py`) masque mots de passe, jetons,
  en-têtes `Authorization`, cookies, clés API, numéros de carte, CVC, IBAN et
  codes OTP, qu'ils soient passés en paramètre ou glissés dans le message.
  Les requêtes SQL ne sont jamais journalisées (`django.db.backends` en
  WARNING). Le `client_secret` de paiement n'apparaît dans aucun journal
  (contrôle du 2026-12-24). Règles détaillées dans
  [CLASSIFICATION_DONNEES.md](CLASSIFICATION_DONNEES.md).
- **Injection** : le JSON échappe retours à la ligne et caractères de
  contrôle ; une saisie ne peut pas fabriquer une fausse ligne (V16.4.1).
- **Exploitation** : le tableau de bord Grafana `secondemand.json` et la
  procédure [INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md) s'appuient sur ces
  journaux.

## Protection du journal d'audit

Le journal est en ajout seul (V16.4.2) : un déclencheur PostgreSQL
(`backend/apps/audit/migrations/0003_journal_ajout_seul.py`) refuse toute
modification et toute suppression d'une entrée de moins de 30 jours. Limite :
le propriétaire de la table peut désactiver ce déclencheur.

## Écart connu

- **Pas de système de journaux séparé** (V16.4.3) : les journaux restent sur
  l'hôte des conteneurs. Un envoi vers Loki (ou équivalent) les mettrait à
  l'abri d'une compromission de l'hôte. Porteur : P4.
