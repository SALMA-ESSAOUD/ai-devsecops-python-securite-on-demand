# Procédure de réponse aux incidents — SecOnDemand

> **Version :** 1.1 (paiement Hyperswitch à la place de Stripe)  
> **Date :** 2026-12-04, mise à jour le 2026-12-26  
> **Statut :** Approuvé  
> **Propriétaire :** Équipe Sécurité SecOnDemand

---

## Table des matières

1. [Objectif et périmètre](#1-objectif-et-périmètre)
2. [Définitions et classification](#2-définitions-et-classification)
3. [Rôles et responsabilités](#3-rôles-et-responsabilités)
4. [Canaux de détection](#4-canaux-de-détection)
5. [Phases de réponse](#5-phases-de-réponse)
   - [5.1 Préparation](#51-préparation)
   - [5.2 Détection et signalement](#52-détection-et-signalement)
   - [5.3 Analyse et triage](#53-analyse-et-triage)
   - [5.4 Confinement](#54-confinement)
   - [5.5 Éradication](#55-éradication)
   - [5.6 Rétablissement](#56-rétablissement)
   - [5.7 Clôture et retour d'expérience](#57-clôture-et-retour-dexpérience)
6. [Protocoles de communication](#6-protocoles-de-communication)
7. [Préservation des preuves et forensique](#7-préservation-des-preuves-et-forensique)
8. [Scénarios spécifiques](#8-scénarios-spécifiques)
9. [Modèle de fiche d'incident](#9-modèle-de-fiche-dincident)
10. [Modèle de revue post-incident](#10-modèle-de-revue-post-incident)
11. [Références et documents liés](#11-références-et-documents-liés)

---

## 1. Objectif et périmètre

### 1.1 Objectif

Ce document définit les procédures opérationnelles à suivre lorsqu'un incident de sécurité est détecté sur la plateforme SecOnDemand. Il vise à :

- Réduire le temps de réponse et limiter l'impact des incidents.
- Préserver les preuves nécessaires à l'analyse forensique.
- Garantir une communication claire et maîtrisée en interne et vers les tiers.
- Améliorer en continu la posture de sécurité grâce aux retours d'expérience.

### 1.2 Périmètre

Cette procédure couvre l'ensemble du système SecOnDemand :

| Composant | Description |
|-----------|-------------|
| Backend Django 5.2 / DRF | API REST, authentification JWT, webhooks de paiement |
| Frontend React | Interface web (`web/`) |
| Base de données PostgreSQL 17 | Données utilisateurs, commandes, événements de paiement |
| Paiement Hyperswitch (API, SDK, Control Center) | Webhooks signés HMAC-SHA512, paiement relu par l'API, anti-rejeu `ProcessedPaymentEvent` |
| Infrastructure Docker | Réseau `backend_net`, nginx, Gunicorn |
| Pipeline CI/CD | GitHub Actions (lint, tests, SCA, Schemathesis) |

Sont exclus : l'infrastructure physique des hébergeurs, les processeurs de paiement reliés à Hyperswitch, et les terminaux personnels des utilisateurs finaux.

---

## 2. Définitions et classification

### 2.1 Définition d'un incident de sécurité

Un **incident de sécurité** est tout événement réel ou suspecté qui compromet, ou risque de compromettre, la confidentialité, l'intégrité ou la disponibilité des données et services SecOnDemand.

### 2.2 Niveaux de sévérité

| Niveau | Libellé | Critères | Délai de réponse initial | Délai de résolution cible |
|--------|---------|----------|--------------------------|---------------------------|
| **P1** | Critique | Fuite de données personnelles ou de paiement confirmée ; service totalement indisponible ; accès non autorisé à la production | < 15 minutes | < 4 heures |
| **P2** | Élevé | Tentative d'intrusion active ; anomalie de paiement non expliquée ; dégradation significative des performances | < 30 minutes | < 8 heures |
| **P3** | Modéré | Comportement suspect isolé ; alerte SCA (CVE haute) sans exploitation confirmée ; erreur d'autorisation ponctuelle | < 2 heures | < 24 heures |
| **P4** | Faible | Anomalie de configuration non critique ; avertissement de scan ; incident potentiel non confirmé | < 24 heures | < 72 heures |

### 2.3 Matrice de classification par type

| Type d'incident | Exemples | Sévérité par défaut |
|-----------------|----------|----------------------|
| Violation de données | Fuite de tokens JWT, exposition base de données | P1 |
| Fraude au paiement | Webhook Hyperswitch falsifié ou rejoué (T04, T19), clé API volée (T21), remboursement abusif (T22) | P1 |
| Compromission de compte | Vol de credentials admin, escalade de privilège (T10, T11) | P1–P2 |
| Attaque par injection | SQLi, XSS sur l'interface React | P1–P2 |
| Déni de service | Flood d'authentification (T12), flood webhook (T13) | P2–P3 |
| Vulnérabilité logicielle | CVE critique dans une dépendance Python/JS (détectée par SCA) | P2–P3 |
| Compromission de la chaîne CI/CD | Action GitHub compromise (T16), secret leaké | P1–P2 |
| Usurpation d'identité | Credential stuffing (T01), fixation de session (T14) | P2–P3 |
| Falsification de données | Modification non autorisée de `status` ou `amount_cents` (T05, T09, T17) | P2 |

---

## 3. Rôles et responsabilités

### 3.1 Équipe de réponse aux incidents (IRT)

| Rôle | Responsabilités | Contact |
|------|-----------------|---------|
| **Coordinateur d'incident (IC)** | Pilote la réponse, prend les décisions d'escalade, coordonne la communication | `[IC_EMAIL_PLACEHOLDER]` |
| **Analyste sécurité** | Investigation technique, analyse des logs, identification de la cause racine | `[ANALYSTE_EMAIL_PLACEHOLDER]` |
| **Développeur backend** | Correctifs applicatifs (Django/DRF), rollback de déploiement | `[DEV_BACKEND_EMAIL_PLACEHOLDER]` |
| **Développeur frontend** | Correctifs React, invalidation de cache CDN | `[DEV_FRONTEND_EMAIL_PLACEHOLDER]` |
| **Responsable infrastructure** | Actions sur Docker, nginx, base de données, secrets | `[INFRA_EMAIL_PLACEHOLDER]` |
| **Responsable communication** | Communication externe (clients, presse, régulateurs) | `[COMMS_EMAIL_PLACEHOLDER]` |
| **DPO (Délégué à la Protection des Données)** | Évaluation RGPD, notification CNIL si nécessaire | `[DPO_EMAIL_PLACEHOLDER]` |

### 3.2 Escalade

```
Découverte d'anomalie
        │
        ▼
Analyste sécurité (évaluation initiale)
        │
        ├─ P3/P4 ──► Résolution en équipe, IC informé
        │
        └─ P1/P2 ──► IC activé immédiatement
                        │
                        ├─ Données personnelles concernées ──► DPO (< 1h)
                        │
                        ├─ Paiements concernés ──► Responsable infra + Control Center Hyperswitch
                        │
                        └─ Médias ou clients ──► Responsable communication
```

---

## 4. Canaux de détection

### 4.1 Sources d'alerte automatiques

| Source | Ce qu'elle surveille | Outil |
|--------|----------------------|-------|
| GitHub Actions — SCA | CVE dans les dépendances Python/JS (pip-audit, npm audit) | `.github/workflows/sca.yml` |
| GitHub Actions — Schemathesis | Comportements anormaux de l'API (fuzzing contrat OpenAPI) | `.github/workflows/schemathesis.yml` |
| Logs Django | Erreurs 500, tentatives d'authentification échouées, exceptions | Gunicorn / stdout Docker |
| Logs nginx | Anomalies de trafic, erreurs TLS, réponses 4xx/5xx en masse | `/var/log/nginx/` |
| Grafana / Prometheus | Métriques applicatives : latence, taux d'erreur, saturation | Dashboard Grafana (tâche 2.x) |
| Alerte Grafana « Anomalie de paiement (T04) » | Webhooks à signature invalide, paiements échoués | `infra/grafana/alerting/alertes.yml` |
| Control Center Hyperswitch | Paiements, remboursements et webhooks en échec (consultation manuelle) | *Operations → Payments / Refunds*, *Developers → Webhooks* |

### 4.2 Signalement humain

Tout membre de l'équipe ou utilisateur peut signaler un incident via :

- **Canal Slack sécurité** : `#security-incidents`
- **Email d'urgence** : `security@secondemand.example` *(placeholder)*
- **Issue GitHub privée** : dépôt `secondemand/security` (accès restreint)

---

## 5. Phases de réponse

### 5.1 Préparation

Avant tout incident, s'assurer que les éléments suivants sont en place :

- [ ] Accès aux logs de production disponible pour l'équipe IRT
- [ ] Clés de déchiffrement et secrets d'accès stockés dans un gestionnaire de secrets (jamais en clair)
- [ ] Runbooks de rollback testés pour chaque service Docker
- [ ] Contacts d'escalade à jour dans ce document
- [ ] Liste des secrets à rotation d'urgence documentée (voir §5.4)
- [ ] Sauvegardes PostgreSQL vérifiées et restaurables
- [ ] Accès au Control Center Hyperswitch vérifié pour l'IRT (tunnel SSH sur le staging, port 9000 fermé)
- [ ] Rotation de `HYPERSWITCH_API_KEY` et `HYPERSWITCH_WEBHOOK_KEY` connue de l'équipe ([ROTATION_SECRETS.md](ROTATION_SECRETS.md))

---

### 5.2 Détection et signalement

**Dès la détection d'une anomalie :**

1. **Horodater** immédiatement : noter l'heure UTC de détection.
2. **Ne pas modifier** les artefacts suspects (logs, fichiers, processus).
3. **Ouvrir une fiche d'incident** en utilisant le modèle §9 (canal Slack ou email sécurité).
4. **Notifier le coordinateur d'incident** si sévérité P1 ou P2.
5. **Préserver une capture initiale** : screenshot, export de logs bruts, sortie de commande.

**Questions à répondre immédiatement :**

- Quand a commencé l'anomalie (première trace dans les logs) ?
- Quels systèmes ou données sont potentiellement affectés ?
- L'incident est-il toujours en cours ?
- Y a-t-il eu accès à des données personnelles ou de paiement ?

---

### 5.3 Analyse et triage

**Objectif :** Comprendre la nature, l'étendue et l'origine de l'incident.

#### Collecte d'informations

```bash
# Logs Django (conteneur backend)
docker logs secondemand_backend --since 2h --timestamps 2>&1 | tee /tmp/incident_django.log

# Logs nginx
docker logs secondemand_nginx --since 2h --timestamps 2>&1 | tee /tmp/incident_nginx.log

# État des conteneurs
docker ps -a

# Connexions actives à PostgreSQL
docker exec secondemand_db psql -U postgres -c "SELECT pid, usename, application_name, client_addr, state, query FROM pg_stat_activity WHERE state != 'idle';"

# Dernières modifications de fichiers (détection d'altération)
docker exec secondemand_backend find /app -newer /app/manage.py -type f 2>/dev/null
```

#### Analyse des patterns d'attaque

| Menace du modèle | Indicateurs à chercher dans les logs |
|------------------|--------------------------------------|
| T01 — Credential stuffing | `> 5 tentatives login / 15 min` pour une même IP ou email |
| T02 — Vol de token JWT | Token utilisé depuis plusieurs IPs géographiquement distantes |
| T03 — Falsification JWT | Erreur `InvalidSignatureError` dans les logs d'authentification |
| T04 — Rejeu ou falsification de webhook | Journal d'audit : `paiement_echec`, « signature webhook invalide » ; réponse `already_processed` pour un `event_id` déjà vu |
| T19 — Faux webhook bien signé | Journal d'audit : « Webhook signé non confirmé par l'API Hyperswitch » (clé de signature sans doute volée) |
| T10/T11 — Escalade / BOLA | Accès à `/api/admin/` par un compte non-admin ; accès à l'objet d'un autre user |
| T12 — Flood auth | Taux de requêtes > 100/jour sur `/api/auth/login/` depuis une IP |
| T13 — Flood webhook | Rafale de POST sur `/api/payments/webhook/` avec signatures invalides |
| T16 — Supply chain | Commit non attendu dans `.github/workflows/` ou `requirements.txt` |

#### Décision de triage

À l'issue de l'analyse, l'IC documente :

- La **cause probable** (hypothèse la plus vraisemblable)
- Le **périmètre d'impact** (systèmes, données, utilisateurs concernés)
- Le **niveau de sévérité confirmé** (P1–P4)
- La **décision de confinement** (passage à §5.4)

---

### 5.4 Confinement

L'objectif du confinement est de stopper la propagation **sans détruire les preuves**.

#### Actions par type d'incident

**Compromission de compte ou token :**

```bash
# Invalider tous les tokens JWT de l'utilisateur compromis
# (via endpoint admin ou directement en base si l'admin est compromis)
docker exec secondemand_backend python manage.py shell -c "
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
from django.contrib.auth import get_user_model
User = get_user_model()
user = User.objects.get(email='[EMAIL_COMPROMIS]')
tokens = OutstandingToken.objects.filter(user=user)
for t in tokens:
    BlacklistedToken.objects.get_or_create(token=t)
print(f'{tokens.count()} tokens invalidés')
"

# Désactiver le compte si nécessaire
docker exec secondemand_backend python manage.py shell -c "
from django.contrib.auth import get_user_model
User = get_user_model()
User.objects.filter(email='[EMAIL_COMPROMIS]').update(is_active=False)
"
```

**Déni de service (flood d'authentification ou webhook) :**

```bash
# Bloquer une IP suspecte au niveau nginx (ajouter dans nginx.conf)
# deny [IP_SUSPECTE];

# Recharger nginx sans interruption
docker exec secondemand_nginx nginx -s reload
```

**Secret Hyperswitch compromis :**

*Clé API (`HYPERSWITCH_API_KEY`)* : elle permet de créer des paiements et des remboursements, à traiter en premier.

1. Créer une nouvelle clé dans le Control Center : *Developers → API Keys*.
2. La mettre dans le `.env` de la machine, puis recréer le backend avec les mêmes fichiers `-f` que le déploiement : `docker compose … up -d backend` (`restart` ne relit pas le `.env`).
3. Supprimer l'ancienne clé dans le Control Center.
4. Chercher un remboursement ou un paiement inconnu dans *Operations → Refunds* et *Operations → Payments*.

*Clé de signature des webhooks (`HYPERSWITCH_WEBHOOK_KEY`)* :

1. Changer la *Payment Response Hash Key* du profil (commande dans [PAIEMENT_HYPERSWITCH.md](PAIEMENT_HYPERSWITCH.md)).
2. Mettre la même valeur dans le `.env` et recréer le backend, comme ci-dessus.
3. Vérifier que les webhooks sont de nouveau acceptés. Ceux refusés entre-temps sont renvoyés par Hyperswitch.

Même avec cette clé, un faux webhook ne suffit pas à livrer une commande : le backend relit le paiement par l'API (T19). Noter la rotation dans [ROTATION_SECRETS.md](ROTATION_SECRETS.md), section 5.

**Secret Django (`SECRET_KEY`) compromis :**

> ⚠️ Toute rotation de `SECRET_KEY` invalide **toutes les sessions et tokens JWT** actifs.

1. Générer une nouvelle clé : `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`
2. Mettre à jour `SECRET_KEY` dans les secrets de déploiement.
3. Redémarrer tous les conteneurs applicatifs.
4. Informer les utilisateurs que leur session a été invalidée.

**CVE critique dans une dépendance (SCA) :**

1. Identifier le paquet et la version corrigée dans le rapport `pip-audit-report.json`.
2. Mettre à jour `backend/requirements.txt` avec la version sécurisée.
3. Ouvrir une PR d'urgence avec le correctif.
4. Déclencher manuellement le workflow CI pour validation rapide.
5. Déployer en production dès la validation CI.

**Compromission du pipeline CI/CD :**

1. Suspendre tous les workflows GitHub Actions : *Settings → Actions → Disable Actions*.
2. Auditer les commits récents sur `.github/workflows/` et `requirements.txt`.
3. Vérifier l'intégrité des SHA d'actions épinglées.
4. Révoquer et régénérer tous les secrets GitHub Actions concernés.
5. Réactiver les workflows après validation.

---

### 5.5 Éradication

Une fois l'incident contenu, éliminer la cause racine :

1. **Identifier et corriger** la vulnérabilité ou la misconfiguration à l'origine de l'incident.
2. **Supprimer les artefacts malveillants** : comptes créés par l'attaquant, backdoors, scripts.
3. **Mettre à jour les dépendances** si une CVE est en cause.
4. **Patcher le code** si une faille applicative est identifiée (ouvrir une PR sécurité).
5. **Vérifier l'intégrité** des images Docker déployées : comparer les checksums avec le registre.
6. **Révoquer et regénérer** tous les secrets potentiellement exposés.

**Checklist d'éradication :**

- [ ] Cause racine identifiée et documentée
- [ ] Correctif développé, reviewé et testé
- [ ] Dépendances vulnérables mises à jour dans `requirements.txt` / `package.json`
- [ ] Secrets compromis révoqués et régénérés
- [ ] Accès non autorisés révoqués (comptes, tokens, clés API)
- [ ] Images Docker reconstruites proprement si nécessaire
- [ ] Scan SCA relancé et validé

---

### 5.6 Rétablissement

Restaurer le service en production de manière sécurisée et progressive.

#### Étapes de rétablissement

1. **Valider le correctif** en environnement de staging (si disponible) ou via la CI.
2. **Déployer progressivement** : redémarrer les conteneurs un par un.
3. **Surveiller activement** pendant au moins 2 heures après le déploiement :
   - Taux d'erreur dans les logs
   - Métriques Grafana (latence, saturation)
   - Paiements et webhooks dans le Control Center Hyperswitch (si incident lié aux paiements)
4. **Confirmer la résolution** : vérifier que les indicateurs d'alerte ont disparu.
5. **Lever le confinement** progressivement (réouvrir les IPs bloquées si approprié, réactiver les comptes).
6. **Mettre à jour la fiche d'incident** avec l'heure de résolution et les actions prises.

#### Critères de retour à la normale

- Aucun indicateur d'activité malveillante dans les logs sur 30 minutes consécutives
- Tous les services répondent nominalement (health check `/api/health/` retourne 200)
- Équipe IRT en accord sur la résolution

---

### 5.7 Clôture et retour d'expérience

**Délai de la réunion post-incident :**

| Sévérité | Délai |
|----------|-------|
| P1 | ≤ 24 heures après résolution |
| P2 | ≤ 48 heures après résolution |
| P3/P4 | ≤ 1 semaine après résolution |

**Livrables de la clôture :**

1. Fiche d'incident complète (§9) archivée dans `docs/securite/incidents/INCIDENT_YYYY-MM-DD_[ID].md`
2. Rapport post-incident (§10) partagé avec l'équipe
3. Actions correctives enregistrées comme issues GitHub avec priorité
4. Mise à jour du modèle de menaces si une nouvelle menace a été identifiée (`docs/threat-model/THREAT_MODEL.md`)
5. Mise à jour de ce document si la procédure doit être améliorée

---

## 6. Protocoles de communication

### 6.1 Communication interne

| Situation | Canal | Délai |
|-----------|-------|-------|
| Incident P1 détecté | Appel direct IC + Slack `#security-incidents` | Immédiat |
| Mise à jour de statut | Slack `#security-incidents` | Toutes les 30 min (P1) / 1h (P2) |
| Résolution confirmée | Slack + email équipe | Dès confirmation |

**Règle de confidentialité :** Ne jamais partager de détails techniques de l'incident sur des canaux non chiffrés ou publics avant la résolution complète.

### 6.2 Communication vers les tiers

#### Clients affectés

Notifier les clients uniquement si leurs données personnelles ou de paiement ont été exposées. La notification doit :

- Être envoyée dans les **72 heures** suivant la confirmation de la violation (exigence RGPD Art. 33-34).
- Décrire la nature des données exposées sans révéler les détails techniques exploitables.
- Inclure les actions prises et les mesures de protection recommandées aux utilisateurs.
- Être validée par le DPO et le Responsable communication avant envoi.

#### CNIL (si données personnelles de résidents UE concernées)

- Notification obligatoire dans les **72 heures** (Art. 33 RGPD) si risque pour les droits et libertés.
- Formulaire disponible sur [notifications.cnil.fr](https://notifications.cnil.fr/).

#### Hyperswitch et processeurs de paiement

- Hyperswitch est hébergé par l'équipe : le responsable infrastructure intervient directement, il n'y a pas de support fournisseur à attendre.
- Faille dans Hyperswitch lui-même : la signaler en privé au projet ([github.com/juspay/hyperswitch](https://github.com/juspay/hyperswitch), onglet *Security*).
- Avec de vrais processeurs de paiement (aujourd'hui fictifs, mode test), prévenir aussi le processeur concerné.

---

## 7. Préservation des preuves et forensique

### 7.1 Principe de préservation

> **Ne jamais modifier les artefacts suspects avant leur archivage.** Toute modification, même involontaire, compromet la chaîne de preuve.

### 7.2 Collecte des artefacts

```bash
# Créer un répertoire d'archives horodaté
INCIDENT_ID="INC-$(date -u +%Y%m%d-%H%M%S)"
mkdir -p /tmp/forensic/$INCIDENT_ID

# Logs applicatifs (5 dernières heures)
docker logs secondemand_backend --since 5h --timestamps 2>&1 \
  | tee /tmp/forensic/$INCIDENT_ID/backend.log

docker logs secondemand_nginx --since 5h --timestamps 2>&1 \
  | tee /tmp/forensic/$INCIDENT_ID/nginx.log

# Variables d'environnement actives (sans les secrets)
docker exec secondemand_backend env | grep -v "SECRET\|KEY\|PASSWORD\|TOKEN" \
  | tee /tmp/forensic/$INCIDENT_ID/env_safe.txt

# État des tables de base de données sensibles (sans données personnelles)
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
  "SELECT id, event_id, event_type, received_at FROM payments_processedpaymentevent ORDER BY received_at DESC LIMIT 50;"' \
  | tee /tmp/forensic/$INCIDENT_ID/processed_events.txt

# Hash MD5 des fichiers sources critiques
docker exec secondemand_backend find /app -name "*.py" -exec md5sum {} \; \
  | tee /tmp/forensic/$INCIDENT_ID/py_checksums.txt

# Archiver
tar czf /tmp/forensic/$INCIDENT_ID.tar.gz -C /tmp/forensic $INCIDENT_ID
echo "Archive: /tmp/forensic/$INCIDENT_ID.tar.gz"
```

### 7.3 Chaîne de custody

Chaque artefact collecté doit être accompagné de :

- Heure de collecte (UTC)
- Nom de la personne ayant effectué la collecte
- Hachage SHA-256 de l'archive : `sha256sum $INCIDENT_ID.tar.gz`
- Emplacement de stockage sécurisé (hors des systèmes potentiellement compromis)

### 7.4 Ce qu'il ne faut jamais faire

- ❌ Éteindre un conteneur suspect avant la collecte des logs en mémoire
- ❌ Supprimer des fichiers de logs pour "nettoyer"
- ❌ Partager des archives forensiques sur des canaux non chiffrés
- ❌ Lancer des outils de scan agressifs sur un système en production sans accord IC

---

## 8. Scénarios spécifiques

### 8.1 Fuite de données personnelles

**Indicateurs :** Accès inhabituel en base, export massif via l'API, token admin utilisé depuis une IP inconnue.

**Réponse immédiate :**
1. Isoler les tokens suspects (§5.4)
2. Identifier les tables / enregistrements accédés depuis les logs PostgreSQL (`pg_stat_activity`, `log_statement = 'all'`)
3. Évaluer si des données RGPD sont concernées (email, nom, adresse)
4. Notifier DPO immédiatement
5. Préparer la notification CNIL si nécessaire (délai 72h)

---

### 8.2 Fraude au paiement / Webhook Hyperswitch compromis

**Indicateurs :** alerte Grafana « Anomalie de paiement » ; `event_id` en base absents du Control Center ; « Webhook signé non confirmé par l'API Hyperswitch » dans le journal d'audit ; remboursement que personne n'a demandé ; série de paiements refusés (test de cartes, T23).

**Réponse immédiate :**
1. Changer `HYPERSWITCH_WEBHOOK_KEY` si un faux webhook était bien signé, et `HYPERSWITCH_API_KEY` si un paiement ou un remboursement est inconnu (§5.4)
2. Consulter le Control Center : *Operations → Payments*, *Operations → Refunds* et *Developers → Webhooks*
3. Comparer les commandes payées et les `event_id` en base (§7.2) avec les paiements réels de Hyperswitch
4. Si la fraude est en cours, vider `HYPERSWITCH_WEBHOOK_KEY` dans le `.env` et recréer le backend : tous les webhooks sont alors refusés et aucune commande ne passe « payée ». Vider aussi `HYPERSWITCH_API_KEY` bloque les nouveaux paiements et les remboursements
5. Compte administrateur suspect : le désactiver (§5.4), car lui seul peut rembourser (T22, T25)

---

### 8.3 Attaque par déni de service (DoS / DDoS)

**Indicateurs :** Augmentation soudaine du taux de requêtes, temps de réponse > 2 s, erreurs 503 en masse dans nginx.

**Réponse immédiate :**
1. Identifier les IP sources les plus actives : `docker logs secondemand_nginx --since 30m | awk '{print $1}' | sort | uniq -c | sort -rn | head -20`
2. Bloquer les IP offensantes dans nginx (§5.4)
3. Vérifier l'efficacité des throttles DRF (`AnonRateThrottle`, `LoginRateThrottle`)
4. Envisager un CDN ou un WAF si l'attaque est distribuée (hors périmètre applicatif)

---

### 8.4 Compromission de credentials admin

**Indicateurs :** Connexion admin depuis une IP ou un user-agent inhabituel, actions anormales dans le journal d'audit.

**Réponse immédiate :**
1. Désactiver le compte admin compromis immédiatement (§5.4)
2. Invalider tous ses tokens JWT actifs (§5.4)
3. Auditer les actions récentes depuis ce compte dans les logs
4. Vérifier qu'aucun compte admin supplémentaire n'a été créé
5. Réinitialiser le mot de passe via un canal sécurisé hors-bande

---

### 8.5 CVE critique dans une dépendance (alerte SCA)

**Indicateurs :** Job `pip-audit` ou `npm audit` en échec dans GitHub Actions avec sévérité CRITICAL ou HIGH.

**Réponse immédiate :**
1. Télécharger le rapport `pip-audit-report.json` depuis les artefacts CI
2. Identifier le paquet, la CVE, et la version corrigée
3. Évaluer si la vulnérabilité est **exploitable** dans le contexte SecOnDemand
4. Si exploitable : traiter comme P2, appliquer le patch en urgence
5. Si non exploitable immédiatement : traiter comme P3, planifier le patch dans le sprint en cours

**Exemple de fix rapide (Python) :**
```bash
# Dans backend/requirements.txt
# Remplacer la version vulnérable par la version corrigée
# Ex. : PyJWT==2.9.0 → PyJWT==2.13.0

# Vérifier localement
pip install -r requirements.txt
pip-audit -r requirements.txt
```

---

### 8.6 Compromission de la chaîne CI/CD

**Indicateurs :** Commit non autorisé dans `.github/workflows/`, SHA d'action modifié, secret GitHub exposé dans les logs.

**Réponse immédiate :**
1. Désactiver **immédiatement** GitHub Actions (*Settings → Actions → Disable Actions*)
2. Auditer tous les commits récents sur `main` et les branches actives
3. Vérifier l'intégrité des SHA d'actions épinglées par rapport au modèle de menaces (T16)
4. Révoquer et régénérer tous les secrets GitHub Actions
5. Ne réactiver Actions qu'après validation complète
6. Contacter GitHub Security si nécessaire : [github.com/security](https://github.com/security)

---

## 9. Modèle de fiche d'incident

```markdown
# Fiche d'incident — [ID_INCIDENT]

## Informations générales
- **ID :** INC-YYYY-MM-DD-NNN
- **Date/heure de détection :** YYYY-MM-DD HH:MM UTC
- **Date/heure de résolution :** YYYY-MM-DD HH:MM UTC (remplir à la clôture)
- **Sévérité :** P1 / P2 / P3 / P4
- **Type d'incident :** (voir matrice §2.3)
- **Coordinateur d'incident :** [Nom]
- **Membres IRT activés :** [Liste]

## Description
Décrire en 2-3 phrases l'incident tel qu'il a été détecté initialement.

## Chronologie
| Heure (UTC) | Événement |
|-------------|-----------|
| HH:MM | Première détection |
| HH:MM | Notification IC |
| HH:MM | ... |
| HH:MM | Résolution confirmée |

## Systèmes affectés
- [ ] Backend Django
- [ ] Base de données PostgreSQL
- [ ] Paiement Hyperswitch
- [ ] Frontend React
- [ ] Pipeline CI/CD
- [ ] Autre : ___

## Données exposées
- [ ] Aucune donnée exposée
- [ ] Données personnelles (RGPD) → Notifier DPO
- [ ] Données de paiement → Vérifier dans Hyperswitch, prévenir le processeur concerné
- [ ] Credentials/secrets → Rotation immédiate

## Cause racine
Décrire la cause racine identifiée après analyse.

## Actions de confinement
Lister les actions de confinement effectuées avec horodatage.

## Actions d'éradication
Lister les correctifs appliqués.

## Artefacts forensiques
- Chemin de l'archive : `/tmp/forensic/INC-YYYY-MM-DD-NNN.tar.gz`
- SHA-256 : `[hash]`
- Collecté par : [Nom] à [HH:MM UTC]

## Statut de notification
- [ ] DPO notifié le : ___
- [ ] CNIL notifiée le : ___ (si applicable)
- [ ] Clients notifiés le : ___ (si applicable)
- [ ] Processeur de paiement notifié le : ___ (si applicable)
```

---

## 10. Modèle de revue post-incident

```markdown
# Revue post-incident — [ID_INCIDENT]

## Résumé exécutif
Résumer l'incident en 5 lignes maximum pour un lecteur non-technique.

## Chronologie détaillée
Chronologie complète de la détection à la résolution.

## Analyse de la cause racine (5 Pourquoi)

**Pourquoi 1 :** [Symptôme observé]
**Pourquoi 2 :** [Cause directe]
**Pourquoi 3 :** [Cause intermédiaire]
**Pourquoi 4 :** [Cause systémique]
**Pourquoi 5 :** [Cause racine fondamentale]

## Ce qui a bien fonctionné
- 

## Ce qui doit être amélioré
- 

## Actions correctives

| Action | Responsable | Priorité | Délai | Issue GitHub |
|--------|-------------|----------|-------|--------------|
| | | P1/P2/P3 | | # |

## Mise à jour du modèle de menaces
- [ ] Aucune mise à jour nécessaire
- [ ] Nouvelle menace ajoutée : [ID]
- [ ] Contre-mesure mise à jour : [ID]

## Mise à jour de cette procédure
- [ ] Aucune mise à jour nécessaire
- [ ] Section modifiée : [§X.X]
```

---

## 11. Références et documents liés

| Document | Chemin | Description |
|----------|--------|-------------|
| Modèle de menaces STRIDE | `docs/threat-model/THREAT_MODEL.md` | 32 menaces T01–T32, contre-mesures |
| Matrice de traçabilité | `docs/threat-model/TRACEABILITY.md` | Lien menaces ↔ tests ↔ code |
| IAM et contrôle d'accès | `docs/iam.md` | Rôles, permissions, JWT |
| Workflow SCA | `.github/workflows/sca.yml` | pip-audit, npm audit, SBOM Syft |
| Workflow Schemathesis | `.github/workflows/schemathesis.yml` | Fuzzing API contrat OpenAPI |
| RGPD — Article 33 | [cnil.fr](https://www.cnil.fr/fr/la-notification-des-violations-de-donnees-personnelles) | Notification de violation de données |
| Paiement Hyperswitch | `docs/securite/PAIEMENT_HYPERSWITCH.md` | Installation, clés, webhooks, vérifications |
| Rotation des secrets | `docs/securite/ROTATION_SECRETS.md` | Procédure par secret, journal des rotations |

---

*Document maintenu par l'équipe sécurité SecOnDemand. Toute modification doit faire l'objet d'une PR avec revue par au moins un membre de l'IRT.*
