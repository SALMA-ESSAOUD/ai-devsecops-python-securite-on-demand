# OWASP Mobile Top 10 (2024) : application SecOnDemand

Ce document fait le point sur l'application mobile (`mobile/`, Expo / React Native)
au regard du Top 10 mobile de l'OWASP, édition 2024. Chaque membre de l'équipe
traite les risques de sa partie ; ce document les rassemble, avec la preuve de
chaque mesure. Il complète `OWASP_WEB_API.md`, qui couvre le site et l'API.

Principe commun : l'application n'est qu'un client de l'API déjà testée. Elle ne
décide d'aucun droit, d'aucun prix ni d'aucun paiement ; un utilisateur qui
modifie l'app n'obtient rien de plus que ce que l'API lui accorde.

État au 2026-12-24 : socle (P4), connexion (P1) et paiement / reçus (P2) faits ;
catalogue et commandes (P3) en cours.

| Risque | Intitulé | Porteur | Statut |
|---|---|---|---|
| M1 | Mauvais usage des identifiants | P1, avec P2 pour le lien de paiement | Couvert |
| M2 | Chaîne d'approvisionnement | P4 | Couvert |
| M3 | Authentification et autorisation | P1 | Couvert |
| M4 | Validation des entrées et sorties | P3, avec P2 pour le paiement | Partiel (catalogue et commandes à venir) |
| M5 | Communication non sécurisée | P4 | Couvert |
| M6 | Protection de la vie privée | P3 | À venir |
| M7 | Protection du binaire | P4 | Couvert (MobSF en CI) |
| M8 | Mauvaise configuration | P4 | Couvert |
| M9 | Stockage des données | P1 | Couvert |
| M10 | Cryptographie insuffisante | P2 | Couvert |

## M1 : mauvais usage des identifiants

Partie P1 (détail dans `mobile/README.md`) : aucun secret dans l'app, jetons dans
le Keystore / Keychain, mot de passe et ticket MFA gardés en mémoire seulement.

Partie P2 : le paiement a besoin d'un secret de plus, le `client_secret` que
Hyperswitch associe à un paiement. L'app le reçoit de l'API et le passe à la page
de paiement **dans le fragment de l'URL** (`#cs=…`). Un fragment ne quitte jamais
le téléphone : il n'apparaît ni dans les journaux nginx ni dans l'en-tête
Referer. La page l'efface de la barre d'adresse dès sa lecture. L'app ne
l'enregistre nulle part et ne le journalise pas.

Preuve : `mobile/src/__tests__/paiement.test.ts`, « met le client_secret dans le
fragment, jamais dans le chemin ou la requête ». Essai bout en bout du
2026-12-24 (navigateur piloté par Playwright) : aucune requête vers notre serveur
ne contenait le secret, et les journaux des conteneurs n'en ont aucune trace.

Limite constatée pendant cet essai, menace T32 : l'iframe du SDK Hyperswitch
charge un pixel de télémétrie (`static.scarf.sh`) dont le Referer contient ce
secret. Le problème vient du SDK, pas de l'app, et touche aussi la page web.
Piste : servir un SDK sans télémétrie, ou ajouter une CSP au serveur du SDK.

## M2 : chaîne d'approvisionnement (P4)

Versions figées dans `package.json` et `package-lock.json`, `npm ci` et
`npm audit --audit-level=high` dans `mobile.yml`, actions GitHub épinglées par SHA.

## M3 : authentification et autorisation (P1)

Jetons émis par l'API seulement après le code TOTP ; refresh révoqué à la
déconnexion. Masquer un onglet n'est que de l'affichage : l'API vérifie chaque
requête. Pour les reçus, l'API répond 404 à l'identique pour le reçu d'un autre
client ou un reçu inexistant (T31, `test_securite_bola_metier.py`).

## M4 : validation des entrées et sorties

Partie P2 : avant de mettre un identifiant de commande ou de reçu dans une URL,
l'app vérifie que c'est un UUID ; le `client_secret` doit avoir le format exact
de Hyperswitch, sans quoi l'URL n'est pas construite (pas d'injection de
paramètre). Les messages d'erreur montrés à l'utilisateur sont neutres.
Preuves : « refuse un identifiant de commande qui n'est pas un UUID », « refuse un
client_secret au format inattendu », « refuse un identifiant de reçu qui n'est
pas un UUID ».

Le montant n'est jamais saisi ni envoyé par l'app : seul le numéro de commande
part, le serveur fixe le montant (T20). Preuve : « n'envoie que le numéro de
commande : le serveur fixe le montant ».

Partie P3 (catalogue, commandes) : à venir.

## M5 : communication non sécurisée (P4)

`src/config/api.ts` refuse toute adresse d'API qui n'est pas en HTTPS ; aucun
trafic en clair n'est autorisé. La page de paiement est ouverte sur cette même
adresse HTTPS.

Partie P2 : le lien « page suivante » renvoyé par l'API n'est suivi que s'il
pointe vers notre API ; sinon le jeton partirait ailleurs. Preuve : « ne suit pas
un lien page suivante vers un autre serveur ».

## M6 : protection de la vie privée (P3)

À venir avec le catalogue et les commandes (rapport PDF gardé privé).

## M7 : protection du binaire (P4)

Build Android de production et analyse MobSF de l'APK dans `mobile.yml`.
Le tri des résultats MobSF sera ajouté ici quand le premier rapport sera
disponible.

## M8 : mauvaise configuration (P4)

Aucune permission Android, `allowBackup` désactivé (`app.json`).

Partie P2 : le schéma `secondemand://` ne sert qu'au retour du paiement, et l'app
ne fait confiance à rien de ce qu'il transporte (voir M10 et T29).

## M9 : stockage des données (P1)

Jetons dans `expo-secure-store`, lisibles téléphone déverrouillé seulement,
exclus des sauvegardes, effacés à la déconnexion. Les écrans de paiement et de
reçus n'enregistrent rien sur le téléphone : tout est relu auprès de l'API.

## M10 : cryptographie insuffisante (P2)

L'app ne fait aucune cryptographie maison et ne manipule aucune donnée de carte.

- **Données de carte** : saisies dans l'iframe du SDK Hyperswitch, ouverte dans le
  navigateur sécurisé du système (Custom Tab Android, ASWebAuthenticationSession
  iOS). Elles vont directement à Hyperswitch ; ni l'app ni nos serveurs ne les
  voient. Le périmètre PCI DSS reste celui du site (SAQ A).
- **Transport** : TLS, imposé par le client API (M5) ; la page de paiement est
  servie par la même adresse HTTPS, sous la CSP déjà testée pour le web (T18).
- **Intégrité du paiement** : l'app ne croit ni la page de retour ni le lien
  profond. Après le paiement, elle relit l'état de la commande auprès de l'API,
  et seule la réception du webhook signé HMAC-SHA512, puis relu auprès de
  Hyperswitch, marque la commande payée (T04, T19, T29). Preuve : « après le
  retour, relit la commande jusqu'à la confirmation par le webhook ».
- **Clés** : aucune clé dans l'app. La clé publique Hyperswitch reste côté web ;
  la clé secrète reste côté serveur (T21).

## Essai bout en bout du paiement mobile (2026-12-24)

Sur la pile locale (`http://localhost:8088`, Hyperswitch local), avec un compte
client de test :

1. `POST /api/payments/create-payment-intent/` avec le jeton du client : l'API
   renvoie un `client_secret` au format attendu.
2. Ouverture de `/paiement-mobile/<commande>#cs=…` : la page lit le fragment,
   l'efface de l'adresse et affiche le formulaire du SDK.
3. Carte de test 4242 4242 4242 4242 : paiement accepté, la page renvoie vers
   `secondemand://paiement?commande=<commande>`.
4. Quelques secondes plus tard, l'API donne la commande « payée » et le reçu
   `REC-20261224-0001` apparaît dans `/api/payments/recus/`.

Hôtes ayant reçu le `client_secret` pendant l'essai : Hyperswitch (API 8080, SDK
9050, journalisation 3103) et `static.scarf.sh` (T32). Notre serveur : aucun.

## Essai sur un vrai téléphone Android (2026-12-24)

Même parcours, depuis l'app ouverte dans Expo Go sur un téléphone Android en
4G/5G. L'app locale était exposée le temps de l'essai par des tunnels HTTPS
temporaires (Cloudflare), coupés ensuite.

- Connexion avec un compte client ; le jeton d'accès expiré a été renouvelé tout
  seul (`POST /api/auth/refresh/` dans les journaux nginx), sans retour à
  l'écran de connexion (P1).
- Onglet Paiement : la commande en attente apparaît ; « Payer » ouvre la page de
  paiement dans le navigateur du téléphone, avec le bon montant.
- Carte de test acceptée ; retour dans l'app ; la commande passe à « payée »
  (21:30 UTC) et le reçu `REC-20261224-0004` est émis.

Deux difficultés propres à l'installation de test, sans effet sur le code de
l'app : le SDK Hyperswitch tourne en mode développement (lent à charger à
distance), et son serveur de développement refuse d'être chargé depuis un autre
site ; il a été autorisé pour l'essai seulement. En production, le SDK serait
servi en version compilée, sur un sous-domaine du site.
