# SecOnDemand Mobile — socle P4

Expo React Native TypeScript. Écrans placeholders : Connexion (P1), Catalogue et Commandes (P3), Paiement et Reçus (P2). Socle, client API et pipeline : P4 Salma Essaoud.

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
Jetons via expo-secure-store (P1, M1/M9), aucun secret dans l'app.
