# OWASP Mobile Top 10 (2024) : application SecOnDemand

Ce document fait le point sur l'application mobile (`mobile/`, Expo / React Native)
au regard du Top 10 mobile de l'OWASP, édition 2024. Chaque membre de l'équipe
traite les risques de sa partie ; ce document les rassemble, avec la preuve de
chaque mesure. Il complète [`ASVS.md`](ASVS.md) et le
[modèle de menaces](../threat-model/THREAT_MODEL.md), qui couvrent le site et l'API.

Principe commun : l'application n'est qu'un client de l'API déjà testée. Elle ne
décide d'aucun droit, d'aucun prix ni d'aucun paiement ; un utilisateur qui
modifie l'app n'obtient rien de plus que ce que l'API lui accorde.

État au 2026-12-26 : socle (P4), connexion (P1), paiement / reçus (P2) et
catalogue / commandes / rapport (P3) faits. Connexion et paiement ont été essayés
sur Android, la partie P3 sur iPhone (pile locale, puis staging) ; reste l'essai de
la partie P3 sur Android.

| Risque | Intitulé | Porteur | Statut |
|---|---|---|---|
| M1 | Mauvais usage des identifiants | P1, avec P2 pour le lien de paiement | Couvert |
| M2 | Chaîne d'approvisionnement | P4 | Couvert |
| M3 | Authentification et autorisation | P1 | Couvert |
| M4 | Validation des entrées et sorties | P3, avec P2 pour le paiement | Couvert |
| M5 | Communication non sécurisée | P4 | Couvert |
| M6 | Protection de la vie privée | P3 | Couvert (essai sur Android à faire) |
| M7 | Protection du binaire | P4 | Couvert (MobSF en CI, rapport trié le 2026-12-25 ; résultats non bloquants) |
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
Corrigé le 2026-12-25 sur le staging : nginx retire le pixel de la page du SDK
et y pose une CSP `img-src` sans static.scarf.sh (test
`tests-navigateur/test_t32_pixel_scarf.py`).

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

Partie P3 (catalogue, commandes, rapport), preuves dans
`mobile/src/__tests__/missions.test.tsx` :

- **Périmètre** : domaine ou adresse IP validés avant l'envoi, avec les mêmes
  règles que le site (caractères de contrôle, `localhost` et domaines internes
  refusés). C'est un confort de saisie : l'API revalide tout. Preuves : « refuse
  domaine … », « une saisie invalide ne part pas vers l'API ».
- **Commande** : seuls l'offre et le périmètre partent, jamais le prix ni l'état.
  Preuve : « n'envoie que l'offre et le périmètre, jamais le prix ni l'état ».
- **Affichage** : les textes de l'API passent par `<Text>`, sans HTML ni WebView.
  Preuve : « affiche les textes de l'API tels quels, sans les interpréter ».
- **Rapport** : l'app ne suit que le lien de téléchargement de notre API, puis
  vérifie le type, l'en-tête PDF et l'empreinte SHA-256. Preuves : « ne suit pas
  un lien vers un autre serveur ou une autre route », « refuse un fichier qui
  n'est pas un PDF », « efface un PDF dont l'empreinte est fausse ».

## M5 : communication non sécurisée (P4)

`src/config/api.ts` refuse toute adresse d'API qui n'est pas en HTTPS ; aucun
trafic en clair n'est autorisé. La page de paiement est ouverte sur cette même
adresse HTTPS.

Partie P2 : le lien « page suivante » renvoyé par l'API n'est suivi que s'il
pointe vers notre API ; sinon le jeton partirait ailleurs. Preuve : « ne suit pas
un lien page suivante vers un autre serveur ».

## M6 : protection de la vie privée (P3)

Le rapport de mission décrit les failles d'un client : c'est la donnée la plus
sensible de l'app.

- **Stockage privé** : le PDF est écrit dans le cache privé de l'app
  (`src/missions/rapport.ts`), jamais dans Téléchargements ni sur la carte SD.
  Son nom est construit par l'app, celui du serveur n'est qu'affiché. Preuve :
  « range le PDF dans l'espace privé, sous un nom choisi par l'app ».
- **Permissions** : l'accès au stockage partagé est retiré du manifeste Android
  (`blockedPermissions` dans `app.json`), alors qu'une dépendance le demandait.
- **Effacement** : les rapports sont supprimés à la déconnexion et à l'expiration
  de la session. Preuve : « efface tous les rapports à la fin de la session ».
- **Journaux** : la règle ESLint `no-console` bloque en CI tout message de
  journal, donc toute donnée personnelle qui s'y trouverait.

Limite : pour l'afficher, l'app prête le PDF en lecture au lecteur choisi par
l'utilisateur. Ce lecteur peut en garder une copie, hors du contrôle de l'app.

## M7 : protection du binaire (P4)

Build Android de production dans `mobile.yml`, puis analyse MobSF de l'APK
release : envoi de l'APK à MobSF, scan, rapports JSON et PDF gardés en
artefact du workflow (`mobsf-report`, 14 jours). Le job échoue si l'upload
ou le scan échoue ; les résultats ne bloquent pas encore la CI.

Le rapport du 2026-12-25 est trié plus bas (« Tri du rapport MobSF ») : un vrai
positif corrigé, deux acceptés pour une app non diffusée, aucun constat dans le
code écrit par l'équipe. M7 passe donc à « Couvert ». Avant toute diffusion, il
faudra signer l'APK avec une clé de production ; un seuil bloquant pourra alors
être ajouté en CI.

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

## Tri du rapport MobSF (2026-12-25, P2)

Rapport : APK release `ma.secondemand.app` 1.0.0, produit par `mobile.yml` le
2026-12-25 (run 51836122456, commit `f84d2ff`, artefact `mobsf-report`).
Score MobSF : 43/100. Aucun traceur, aucun composant exporté hors bibliothèque,
aucun trafic en clair autorisé par la configuration réseau.

Le score est bas surtout à cause de règles qui visent le code des bibliothèques
(React Native, Expo, OkHttp) et non le nôtre. Chaque constat est classé
ci-dessous.

| Constat MobSF | Gravité | Verdict | Explication et suite |
|---|---|---|---|
| APK signé avec le certificat de debug, en SHA1withRSA | Élevée | Vrai positif, accepté pour le projet | La CI signe l'APK avec la clé de debug générée par Expo : il sert à l'analyse, il n'est publié nulle part. Avant toute diffusion : clé de signature propre en secret GitHub, signature v2/v3 en SHA-256 (P4). |
| Installation possible sur Android 7 (`minSdk 24`) | Élevée | Vrai positif, accepté | Valeur par défaut d'Expo SDK 58. Le risque vient des failles non corrigées du téléphone ; nos protections restent côté serveur. À relever si l'app est diffusée. |
| Permission `SYSTEM_ALERT_WINDOW` (dangereuse) | Point chaud | **Vrai positif, corrigé** | Ajoutée par React Native pour le menu de développement ; l'app ne s'en sert pas. Retirée du manifeste par `blockedPermissions` dans `app.json`. |
| Chiffrement CBC avec bourrage PKCS5/7 | Élevée | Faux positif pour notre usage | Classe d'une bibliothèque (`pz.java`, code obfusqué). Notre code ne fait aucun chiffrement (M10) ; les jetons sont protégés par le Keystore Android via `expo-secure-store`. |
| WebView non sûre, accès aux fichiers depuis une URL | Moyenne | Faux positif | Module `expo/modules/webview/DomWebView` livré avec Expo, jamais utilisé : l'app n'a aucune WebView. Le paiement s'ouvre dans le navigateur du système (Custom Tab). |
| `taskAffinity` sur `BrowserProxyActivity` | Moyenne | Accepté, risque faible | Activité d'`expo-web-browser`, qui ouvre la page de paiement (P2). L'adresse transmise contient le `client_secret` dans le fragment `#cs=` ; il ne vaut que pour une commande au montant fixé par le serveur, et le paiement n'est reconnu qu'après le webhook signé (T28, T29). |
| Récepteur `ProfileInstallReceiver` exporté | Moyenne | Faux positif | Composant AndroidX protégé par la permission `DUMP`, réservée au système. |
| Exécution dynamique de JavaScript (`eval`, `new Function`) | Moyenne | Faux positif | Présente dans le code de React Native et de ses bibliothèques au sein du bundle Hermes. Aucun `eval` ni `new Function` dans `mobile/src` ni `mobile/app`. |
| URL HTTP en clair dans le bundle | Moyenne | Faux positif | Chaînes comme `http://www.w3.org` ou des noms de schémas, jamais appelées. Le client API refuse toute adresse qui n'est pas en HTTPS (M5). |
| « Secrets codés en dur » (1 045 chaînes) | Moyenne | Faux positif | Tables hexadécimales et symboles C++ de Hermes. Aucune clé d'API, aucun jeton, aucun mot de passe : vérifié en cherchant `pk_`, `sk_`, `snd_`, `secret`, `password`, `eyJ`. |
| SHA-1, MD5, aléatoire non sûr, fichiers temporaires, stockage externe, adresse IP, journaux | Faible à moyenne | Faux positifs | Code des bibliothèques (Expo FileSystem, Reanimated, OkHttp, code obfusqué). Notre code ne s'en sert pas ; le stockage externe est bloqué dans le manifeste (M6), et ESLint `no-console` interdit les journaux. |
| Épinglage de certificat détecté | Sûr | Information | Classes d'OkHttp. L'app n'épingle pas de certificat : elle s'appuie sur TLS et sur les autorités du système. |

Contrôle du 2026-12-26 (run 51966072294, commit `26603a3`) : le point chaud sur
les permissions a disparu, aucun constat nouveau, score inchangé (43/100).

Bilan : un vrai positif corrigé (`SYSTEM_ALERT_WINDOW`), deux vrais positifs
acceptés pour une app non diffusée (signature de debug, `minSdk 24`), et aucun
constat dans le code écrit par l'équipe. Une fois la signature de production en
place, le score peut servir de seuil bloquant en CI.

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
9050, journalisation 3103) et `static.scarf.sh` (T32, corrigé depuis sur le
staging). Notre serveur : aucun.

## Essai du catalogue, des commandes et du rapport sur iPhone (2026-12-24)

Partie P3, app ouverte dans Expo Go sur un iPhone. L'app locale était exposée le
temps de l'essai par un tunnel HTTPS temporaire (Cloudflare), coupé ensuite.

| Essai | Résultat | Capture |
|---|---|---|
| Commander avec `localhost` comme périmètre (M4) | Refusé avant l'envoi | [voir](essai-mobile-p3/captures/m4-localhost-refuse.jpg) |
| Commander avec `exemple-fictif.com` | Acceptée ; la commande apparaît dans Paiement avec le prix fixé par le serveur | [voir](essai-mobile-p3/captures/commande-acceptee-paiement.jpg) |
| Suivre une mission livrée | États et dates conformes à ceux du site | [voir](essai-mobile-p3/captures/mission-livree.jpg) |
| Ouvrir le rapport PDF (M6) | Empreinte vérifiée, puis PDF ouvert | [voir](essai-mobile-p3/captures/m6-rapport-ouvert.jpg) |
| Ouvrir Commandes avec un compte administrateur (M3) | Refusé par l'API | [voir](essai-mobile-p3/captures/admin-refuse.jpg) |

Défaut trouvé et corrigé : sur une installation neuve, le volume des rapports
appartenait à root et le dépôt d'un rapport échouait (erreur 500). Le
`backend/Dockerfile` crée maintenant ce dossier avec le bon propriétaire.

Non vérifié pendant cet essai : le même parcours sur Android, et l'effacement du
PDF à la déconnexion, couvert seulement par un test automatique.

## Essai de la partie P3 sur le staging, avec un iPhone (2026-12-26)

App ouverte dans Expo Go, reliée directement au staging en HTTPS
(`https://56-228-156-249.sslip.io`), sans tunnel, avec un compte client créé sur
le staging. Commande suivie : `589311d3-219e-4291-8b23-1ed896cba79f`.

| Essai | Résultat | Capture |
|---|---|---|
| Suivre une commande passée et payée sur le site | « Payée » dans l'app, avec le périmètre et le montant du site | [voir](essai-mobile-p3/captures/staging-commande-payee.jpg) |
| Suivre la mission après le dépôt du rapport | « Livrée », chaque étape datée | [voir](essai-mobile-p3/captures/staging-mission-livree.jpg) |
| Ouvrir le rapport PDF (M4, M6) | Empreinte vérifiée, puis PDF ouvert | [voir](essai-mobile-p3/captures/staging-rapport-ouvert.jpg) |

Le paiement a été fait dans Chrome, sur ordinateur, avec la carte de test. Sur
l'iPhone, la page de paiement échouait (« Le module de paiement n'a pas pu être
chargé »). Cause probable, reproduite dans Chrome en simulant l'erreur de Safari : le
SDK Hyperswitch était servi par son serveur de développement, dont le client de
rechargement ouvre un WebSocket que notre CSP bloque. Le SDK servi depuis ne contient
plus ce client. Le paiement depuis un iPhone reste à revérifier.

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
