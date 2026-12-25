# Gestion et rotation des secrets — SecOnDemand

Propriétaire : P3 (Salma Bender). Pratique DevSecOps Tier 2 « gestion des secrets ».

Aucun secret n'est stocké dans le dépôt : chaque valeur est injectée par l'environnement (fichier `.env` local non versionné, secrets GitHub Actions, coffre de secrets en production). Gitleaks bloque les fuites à deux niveaux : avant le commit (hook pré-commit) et sur tout l'historique à chaque push (`.github/workflows/secrets.yml`).

## 1. Inventaire des secrets

| Secret | Variable | Usage | Responsable | Rotation planifiée | Effet de la rotation |
|---|---|---|---|---|---|
| Clé Django | `DJANGO_SECRET_KEY` | Signature des sessions, des jetons de réinitialisation et des JWT (HS256) | P1 | 6 mois | Toutes les sessions et tous les JWT sont invalidés : reconnexion obligatoire. **Si `TOTP_CLES` est vide**, ajouter d'abord l'ancienne valeur dans `TOTP_CLES`, sinon les MFA déjà activées ne fonctionnent plus |
| Clés des secrets TOTP (facultatif) | `TOTP_CLES` (« nouvelle,ancienne ») | Chiffrement AES-256-GCM des secrets MFA en base | P1 | 12 mois | Aucun si l'ancienne clé est conservée à la suite de la nouvelle ; sinon, MFA à reconfigurer |
| Clés maîtres des rapports | `RAPPORTS_CLES`, `RAPPORTS_CLE_ACTIVE` | Chiffrement AES-256-GCM des clés des rapports | P3 | 12 mois | Aucune interruption (clés versionnées, section 3) |
| Clé API Hyperswitch | `HYPERSWITCH_API_KEY` | Création, lecture et remboursement des paiements (mode test) | P2 | 12 mois | Paiements indisponibles le temps du redéploiement |
| Clé de signature des webhooks Hyperswitch | `HYPERSWITCH_WEBHOOK_KEY` (Payment Response Hash Key) | Vérification HMAC-SHA512 des webhooks | P2 | 12 mois | Webhooks refusés (puis renvoyés par Hyperswitch) entre le changement dans Hyperswitch et le redéploiement |
| Clé Groq | `GROQ_API_KEY` | Appels du chatbot | P4 | 6 mois | Chatbot indisponible le temps du redéploiement |
| Base de données | `POSTGRES_PASSWORD` | Connexion du backend à PostgreSQL | P4 | 12 mois | Redémarrage du backend |
| Grafana | `GRAFANA_ADMIN_PASSWORD` | Compte administrateur de Grafana | P4 | 6 mois | Aucun |

Les valeurs de `.env.example` et des workflows (`changeme…`, `remplacer-par…`, `…-not-for-production`) sont factices : Gitleaks les ignore explicitement (`.gitleaks.toml`). Toute nouvelle exception passe en revue.

## 2. Règles communes

1. **Générer** chaque secret aléatoirement, jamais à la main :
   ```bash
   # Clé Django (50 caractères ou plus)
   python -c "import secrets; print(secrets.token_urlsafe(50))"
   # Clé maître de rapports (32 octets base64url)
   python -c "import os,base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
   ```
2. **Transmettre** un secret uniquement par le coffre de secrets ou les secrets GitHub : jamais par messagerie, ticket, capture d'écran ou commit.
3. **Ne jamais journaliser** un secret : Gitleaks tourne avec `--redact` en CI, et le code ne journalise que des identifiants.
4. **Tracer** chaque rotation (date, secret, auteur) dans le tableau de la section 5.

## 3. Rotation des clés maîtres des rapports (sans interruption)

Chaque rapport est chiffré par sa propre clé de données (DEK), elle-même chiffrée par une clé maître versionnée. La rotation ré-enveloppe ces petites DEK sans réécrire les fichiers.

1. Générer la nouvelle clé (section 2) et l'**ajouter** sans retirer l'ancienne :
   `RAPPORTS_CLES=v1:<ancienne>,v2:<nouvelle>` puis `RAPPORTS_CLE_ACTIVE=v2`.
2. Redéployer le backend. Les nouveaux rapports sont chiffrés avec `v2` ; les anciens restent lisibles avec `v1`.
3. Contrôler sans rien modifier :
   ```bash
   docker compose exec backend python manage.py rotation_cles_rapports --simulation
   ```
4. Lancer la rotation :
   ```bash
   docker compose exec backend python manage.py rotation_cles_rapports
   ```
   Pour chaque rapport, la commande relit le fichier et vérifie son empreinte SHA-256 avant et après le changement, sous verrou et dans une transaction. Un rapport altéré n'est jamais modifié : il est listé en échec et la commande se termine en erreur.
5. Si un échec est signalé, **ne pas retirer l'ancienne clé** : traiter le rapport comme un incident d'intégrité ([INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md)).
6. Si tout est traité, retirer l'ancienne version : `RAPPORTS_CLES=v2:<nouvelle>`, redéployer, puis vérifier le téléchargement d'un rapport ancien.

Garanties couvertes par `backend/tests/test_rotation_cles.py` : fichier inchangé, ancienne clé retirable, simulation sans effet, idempotence, rapport altéré jamais ré-enveloppé, échec fermé si la configuration est invalide.

## 4. Fuite d'un secret

Un secret poussé sur GitHub est **compromis**, même supprimé aussitôt : il reste dans l'historique, les forks et les caches. Supprimer le commit ne suffit pas, la seule réponse est la révocation.

1. **Révoquer d'abord** (dans les 15 minutes, incident P1 de [INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md)) : générer un nouveau secret, le déployer, puis désactiver l'ancien chez le fournisseur (Hyperswitch, Groq) ou dans la configuration.
2. **Mesurer l'impact** : journaux d'audit, Control Center de Hyperswitch (Operations → Payments, Refunds, Developers → Webhooks), consommation Groq, connexions à la base sur la période d'exposition.
3. **Cas particuliers** :
   - `HYPERSWITCH_API_KEY` : créer une nouvelle clé (Developers → API Keys), la déployer, puis supprimer l'ancienne ; vérifier dans Operations → Refunds qu'aucun remboursement inconnu n'a été fait.
   - `HYPERSWITCH_WEBHOOK_KEY` : la changer dans le profil (`payment_response_hash_key`) puis redéployer ; les webhooks refusés entre-temps sont renvoyés par Hyperswitch. Même avec cette clé, un faux webhook ne suffit pas à livrer une commande (relecture du paiement par l'API).
   - `DJANGO_SECRET_KEY` : la rotation invalide tous les JWT et liens de réinitialisation en cours, ce qui est l'effet recherché après une fuite.
   - Clé maître de rapports : ajouter une nouvelle version, lancer la rotation (section 3), puis retirer la version compromise. Les fichiers chiffrés ne sont lisibles qu'avec la clé maître **et** l'accès à la base.
4. **Nettoyer l'historique** seulement après la révocation, si l'équipe le décide (réécriture d'historique concertée, avec `git filter-repo`).
5. **Corriger la cause** : ajouter une règle à `.gitleaks.toml` si le format n'était pas détecté, et vérifier que le hook pré-commit est installé sur tous les postes.

## 5. Journal des rotations

| Date | Secret | Version | Auteur | Motif |
|---|---|---|---|---|
| | | | | |
