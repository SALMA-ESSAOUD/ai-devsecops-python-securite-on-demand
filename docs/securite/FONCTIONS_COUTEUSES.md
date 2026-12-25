# Fonctions coûteuses et disponibilité

Ce document recense les fonctions de SecOnDemand qui prennent du temps ou des
ressources, et dit comment chacune est bornée pour qu'un usage abusif ne rende
pas le service indisponible. Il répond aux exigences ASVS 5.0 V15.1.3 et
V15.2.2 (voir [ASVS.md](ASVS.md)).

## Cadre commun

Le backend tourne avec **2 workers gunicorn** et un **timeout de 30 s**
(`backend/Dockerfile`) ; nginx coupe une requête vers l'API au bout de
**30 s** (`proxy_read_timeout`) et refuse un corps de plus de **10 Mo**
(`client_max_body_size`). Une requête qui bloque un worker pendant 30 s retire
donc la moitié de la capacité du backend : toute dépendance externe doit
répondre bien avant.

Limites globales de l'API (`DEFAULT_THROTTLE_RATES`) : **100 requêtes par jour
pour un anonyme, 1 000 par jour pour un utilisateur connecté**, par IP réelle
ou par compte. Les listes sont paginées à **50 éléments**.

## Inventaire

| Fonction | Pourquoi elle coûte | Protection | Où |
|---|---|---|---|
| **Chatbot** (`POST /api/chat/`) | appel à un LLM externe (Groq), facturé au jeton, réponse en plusieurs secondes | 20 messages par heure et par compte (`chat`) ; message de 2 000 caractères max ; réponse limitée à 512 jetons ; contexte limité aux 10 derniers messages ; blocage après 5 messages refusés ; **délai d'attente de 12 s et un seul nouvel essai** (24 s au pire, sous les 30 s de gunicorn) ; message neutre si Groq est lent ou absent | `apps/chatbot/` |
| **Création de paiement** (`create-payment-intent`) | appel à Hyperswitch, qui appelle lui-même le processeur | 10 créations par heure et par compte, blocage après 5 refus (anti-fraude, T23) ; Hyperswitch bloque une carte après 3 essais par IP ; **délai d'attente de 10 s** ; réponse 503 neutre si Hyperswitch ne répond pas | `apps/payments/antifraude.py`, `hyperswitch_client.py` |
| **Webhook de paiement** | relit le paiement auprès de Hyperswitch avant de le traiter | 300 appels par minute (`WebhookThrottle`) ; signature vérifiée **avant** tout appel sortant ; événement déjà traité ignoré (idempotence) | `apps/payments/views.py` |
| **Remboursement** (admin) | appel à Hyperswitch | admin avec MFA seulement ; un seul remboursement par commande (verrou en base) ; délai de 10 s | `apps/payments/` |
| **Connexion** | Argon2 est volontairement lent (hachage du mot de passe) | throttle de connexion par IP ; verrouillage après 5 échecs pendant 15 min par compte (T01) | `apps/auth/` |
| **Dépôt de rapport** (admin) | téléversement puis chiffrement AES-GCM d'un PDF | admin avec MFA seulement ; 10 Mo max (nginx et `RAPPORT_TAILLE_MAX`) ; signature PDF vérifiée avant chiffrement | `apps/rapports/` |
| **Téléchargement de rapport** | déchiffrement du PDF | propriétaire ou admin ; lien valable 5 min ; throttle utilisateur | `apps/rapports/views.py` |
| **Tableau de bord d'audit** (admin) | agrégations sur le journal d'audit | admin avec MFA seulement ; fenêtre de 24 h ; journal purgé à 90 jours | `apps/audit/dashboard.py` |
| **Listes** (commandes, reçus, catalogue) | lecture en base | pagination à 50 ; l'app mobile s'arrête à 50 pages au plus | `config/settings/base.py`, `mobile/src/payments/api.ts` |

## Ce qui n'est pas nécessaire aujourd'hui

Aucune fonction ne dépasse le timeout de gunicorn dans son pire cas borné, donc
le projet n'utilise ni file de messages ni traitement asynchrone. Si un jour
la génération de rapports ou l'analyse par le LLM devenait plus longue, elle
devrait passer en tâche de fond (Celery ou équivalent) avec une limite de
tâches en parallèle par client.

## Surveillance

L'alerte Grafana « Erreurs serveur 5xx » et la métrique de latence de
`django-prometheus` montrent une saturation ; l'alerte « Backend injoignable »
signale un backend tombé. Voir [INVENTAIRE_JOURNAUX.md](INVENTAIRE_JOURNAUX.md).
