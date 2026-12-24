# SecOnDemand Mobile — socle P4

Expo React Native TypeScript. Écrans : Connexion (P1), Catalogue et Commandes (P3), Paiement et Reçus (P2). Socle, client API et pipeline : P4 Salma Essaoud.

## Démarrage Fedora
```bash
cd mobile
cp .env.example .env
npm install
npx expo start
```
Scanner le QR avec Expo Go sur le même Wi-Fi. API staging HTTPS par défaut.

## OWASP Mobile Top 10 2024 — partie P4
- **M2 Chaîne d'approvisionnement** : versions figées dans package.json, `npm audit` en CI, Dependabot à activer sur mobile/.
- **M5 Communication non sécurisée** : client API HTTPS seulement, rejet explicite de http, aucun trafic en clair.
- **M7 Protection du binaire** : build Android de production, scan MobSF de l'APK en CI.
- **M8 Mauvaise configuration** : permissions Android minimales (aucune), allowBackup désactivé.

## Connexion et comptes — partie P1 (Hind Zabrati)

| Fichier | Rôle |
|---|---|
| `app/connexion.tsx` | Mot de passe, puis code TOTP si la MFA est active |
| `app/compte.tsx` | Profil et déconnexion |
| `app/_layout.tsx` | Sans session, seul l'écran de connexion est accessible |
| `src/auth/` | État de session (`useSession`) et appels d'authentification |
| `src/api/token.ts` | Jetons dans `expo-secure-store` |
| `src/api/client.ts` | `apiFetch` : jeton ajouté, rafraîchi sur un 401, requête rejouée une fois |

Pour les autres écrans : `apiFetch<T>('/api/...')` suffit. Le rafraîchissement
et le retour à la connexion sont automatiques, ne pas les refaire.

La deuxième étape utilise `/api/auth/mfa/connexion/`, qui délivre les jetons.
`/api/auth/mfa/verifier/` sert à revérifier un code dans une session déjà ouverte.

### OWASP Mobile Top 10 2024

| Risque | Mesure | Preuve (`src/__tests__/`) |
|---|---|---|
| **M1** Mauvais usage des identifiants | Aucun secret dans l'app ; mot de passe et ticket MFA en mémoire seulement ; jeton envoyé uniquement à l'API configurée | « le mot de passe n'est jamais enregistré », « le jeton ne part jamais vers un autre serveur » |
| **M3** Authentification et autorisation | Jetons émis par l'API après le code TOTP ; masquer un onglet n'est que de l'affichage, l'API contrôle chaque requête ; refresh révoqué à la déconnexion | « MFA : rien n'est enregistré avant le code », « déconnexion : révoque le refresh courant » |
| **M9** Stockage des données | Keystore/Keychain, lisible téléphone déverrouillé, lié à l'appareil ; effacé à la déconnexion (même hors ligne) et à l'expiration | « les jetons vont dans le stockage sécurisé », « déconnexion hors ligne » |

Limite : la configuration de la MFA (QR code) se fait sur le site web. Un
administrateur sans MFA peut se connecter, mais l'API lui refuse l'administration.

Vérifications : `npm run lint`, `npm run typecheck`, `npm test`.

## Catalogue, commandes et rapport — partie P3 (Salma Bender)

| Fichier | Rôle |
|---|---|
| `app/catalogue.tsx` | Offres et formulaire de commande |
| `app/commandes.tsx` | Liste, détail, avancement et rapport de mission |
| `src/missions/api.ts` | Appels à l'API et messages d'erreur |
| `src/missions/perimetre.ts` | Validation du domaine ou de l'adresse IP |
| `src/missions/rapport.ts` | PDF gardé en privé, vérifié, effacé à la déconnexion |

OWASP M4 et M6 : mesures et preuves dans `docs/securite/OWASP_MOBILE.md`, tests
dans `src/__tests__/missions.test.tsx`.

## Paiement et reçus — partie P2 (Imane Arrach)

| Fichier | Rôle |
|---|---|
| `app/paiement.tsx` | Commandes en attente de paiement, bouton « Payer » |
| `app/recus.tsx` | Liste des reçus et détail |
| `src/payments/api.ts` | Appels à l'API (commandes, paiement, reçus), attente de la confirmation |
| `src/payments/navigateur.ts` | Ouverture de la page de paiement dans le navigateur du téléphone |
| `web/src/payments/PaiementMobile.tsx` | Page web `/paiement-mobile/<commande>` ouverte par l'app |

L'app ne saisit jamais de carte : elle crée le paiement, puis ouvre notre page de
paiement dans le navigateur sécurisé du système, avec le `client_secret` dans le
fragment de l'URL. La page renvoie vers `secondemand://paiement` et l'app relit
l'état de la commande auprès de l'API. Menaces T28 à T32 dans
`docs/threat-model/THREAT_MODEL.md` ; OWASP M1, M4, M10 dans
`docs/securite/OWASP_MOBILE.md`.
