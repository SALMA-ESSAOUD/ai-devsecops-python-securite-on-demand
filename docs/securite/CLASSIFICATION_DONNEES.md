# Classification des données sensibles

Ce document recense les données que SecOnDemand crée ou manipule, leur donne
un niveau de protection et fixe, pour chaque niveau, les règles à respecter.
Il répond aux exigences ASVS 5.0 V14.1.1 et V14.1.2 (voir [ASVS.md](ASVS.md)).

## Niveaux de protection

| Niveau | Définition | Exemples |
|---|---|---|
| **N3 Secret** | Sa fuite donne un accès direct à un compte, à l'argent ou à l'infrastructure | mots de passe, clés API, secrets de signature, client_secret de paiement, jetons |
| **N2 Confidentiel** | Donnée personnelle ou métier qui ne doit être lue que par son propriétaire et l'administrateur | rapports d'audit des clients, commandes, reçus, email, adresse IP |
| **N1 Interne** | Utile à l'exploitation, sans valeur pour un attaquant prise seule | identifiants techniques (UUID), états de commande, métriques |
| **N0 Public** | Publiable sans risque | catalogue des offres, prix affichés |

Un JWT n'est qu'encodé en Base64 : son contenu (identifiant, rôle,
expiration) est lisible par quiconque l'intercepte. Il ne contient donc
aucune donnée de niveau N2 ou N3, et c'est le jeton lui-même qui est classé N3.

## Inventaire

| Donnée | Niveau | Où elle vit | Protection en place |
|---|---|---|---|
| Mot de passe | N3 | table `accounts_user` | haché Argon2, jamais journalisé ni renvoyé |
| Secret TOTP (MFA) | N3 | table `otp_totp_totpdevice` (django-otp) | chiffré en base (AES-256-GCM, clé `TOTP_CLES` ou dérivée de `DJANGO_SECRET_KEY`), jamais renvoyé après l'activation |
| Jetons JWT (accès 15 min, refresh 7 j) | N3 | navigateur (sessionStorage), téléphone (Keystore via expo-secure-store) | signés HS256, rotation du refresh, accès et refresh refusés dès la déconnexion ou le changement de mot de passe, effacés du navigateur |
| Jeton de réinitialisation | N3 | email de l'utilisateur | HMAC-SHA256, 15 min, invalidé dès que le mot de passe change |
| `DJANGO_SECRET_KEY`, `HYPERSWITCH_API_KEY`, `HYPERSWITCH_WEBHOOK_KEY`, `TOTP_CLES`, `GROQ_API_KEY`, clés des rapports | N3 | variables d'environnement, GitHub Secrets | jamais dans le dépôt (Gitleaks en CI), jamais journalisées |
| `client_secret` de paiement | N3 | réponse de `create-payment-intent`, mémoire du navigateur ; fragment `#` de l'URL sur mobile | jamais stocké ni journalisé par le backend ; réponse en `Cache-Control: no-store` |
| Données de carte bancaire | N3 | uniquement dans l'iframe Hyperswitch | ne transitent jamais par nos serveurs (SAQ A) |
| Rapports d'audit (PDF) | N2 | `stockage_rapports/`, hors dossier public | chiffrés AES-256-GCM, lien de téléchargement de 5 min, `no-store` |
| Email, rôle de l'utilisateur | N2 | table `accounts_user` | visible du seul propriétaire et des admins |
| Commandes, reçus, remboursements | N2 | tables `missions_*`, `payments_*` | filtrés par propriétaire (BOLA : même 404 pour l'objet d'autrui) |
| Adresse IP | N2 | journal d'audit | conservée 90 jours puis purgée |
| Messages du chatbot | N2 | table `chatbot_conversationmessage`, et envoyés à Groq | 2 000 caractères max, historique filtré par utilisateur ; pas encore de durée de conservation (voir écarts) |
| Identifiants (UUID), états, métriques | N1 | base, Prometheus | non énumérables |
| Catalogue des offres | N0 | table `catalogue_offre` | modification réservée aux admins |

## Règles par niveau

| Règle | N3 Secret | N2 Confidentiel | N1 Interne |
|---|---|---|---|
| **Chiffrement en transit** | TLS obligatoire | TLS obligatoire | TLS obligatoire |
| **Chiffrement au repos** | haché (mots de passe), chiffré (secrets TOTP) ou hors de la base (autres secrets) | chiffré pour les fichiers (rapports) | non requis |
| **Intégrité** | signature (JWT, webhooks HMAC-SHA512, jetons HMAC) | contrôlée par la machine à états | - |
| **Accès** | personne ne le relit en clair, pas même un admin | propriétaire + admin (MFA obligatoire) | utilisateurs authentifiés |
| **Journalisation** | interdite : masquée par `FiltreDonneesSensibles` | identifiant seulement, jamais le contenu | autorisée |
| **Cache** | interdit (`no-store`) | interdit (`no-store`) | autorisé |
| **Stockage navigateur** | jetons de session seulement | interdit | autorisé |
| **Tiers** | jamais envoyé à un tiers non indispensable | idem | idem |
| **Rétention** | durée de vie du jeton ; secrets tournés | audit 90 jours ; rapports tant que la commande existe ; chatbot à définir | sans limite |

## Écarts connus

- **Volume Postgres non chiffré au repos** : les secrets TOTP et les rapports
  sont chiffrés par l'application, mais les autres données N2 (emails,
  commandes, reçus) sont en clair sur le disque. Relève de l'hébergement (P4).
- **Historique du chatbot** : conservé sans limite de durée. Une purge à
  90 jours, comme pour le journal d'audit, alignerait la rétention N2.
- **T32** (corrigé le 2026-12-25 sur le staging) : le module de paiement
  Hyperswitch envoyait un pixel de télémétrie à static.scarf.sh avec le
  `client_secret` dans le Referer. nginx retire ce pixel et le bloque par CSP ;
  la pile de développement locale, sans nginx devant le SDK, reste exposée
  avec des secrets de test (ASVS V14.2.3).

Ces écarts sont suivis dans [ASVS.md](ASVS.md).
