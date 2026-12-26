# SecOnDemand face à l'OWASP Top 10

**Imane Arrach (P2)**, 19 décembre 2026, mis à jour le 26 décembre 2026.

L'OWASP publie deux listes qui servent de référence pour une application comme la nôtre : le **Top 10 des
applications web** (édition 2025) et le **Top 10 de la sécurité des API** (édition 2023). Pour chaque risque, j'ai
cherché ce que nous avions mis en place, et surtout comment nous pouvons le prouver : un test automatisé qui tourne
à chaque pull request, un outil de la pipeline ou un test manuel avec Burp. Quand une protection est incomplète, je
l'écris.

Les risques propres au chatbot (injection de prompt, fuite du prompt système...) sont traités à part, dans
`OWASP_LLM.md`, et ceux de l'application mobile dans `OWASP_MOBILE.md`.

---

## 1. Top 10 web 2025

### A01. Contrôle d'accès défaillant

C'est le risque n° 1, et pour une plateforme où chaque client a ses commandes, ses reçus et ses rapports, c'est le
plus important. La question est simple : un client peut-il voir ou modifier ce qui appartient à un autre ?

Chez nous, toutes les requêtes passent par un filtre sur le propriétaire (`Commande.objects.du_client(user)`). Si
un client demande l'objet d'un autre, il reçoit exactement la même réponse que pour un objet qui n'existe pas. Il
ne peut donc même pas savoir que l'objet existe. Les fonctions d'administration sont séparées, et un administrateur
ne peut pas non plus payer à la place d'un client. La version 2025 range aussi le SSRF dans cette catégorie : nous
n'appelons jamais une adresse fournie par l'utilisateur, et l'identifiant de paiement est vérifié avant tout appel
à Hyperswitch.

*Preuves :* les 17 tests de `test_securite_bola_metier.py`, `test_securite_autorisation.py` et les tests 1 à 9 de
la campagne Burp 4.2 (le test 5 a été joué après la correction de Vuln-03). Un faux webhook qui cite `../refunds` comme identifiant de paiement est ignoré
(`test_webhook_paiement_inconnu_ignore`).

**Statut : couvert.**

### A02. Mauvaise configuration de sécurité

En production, Django tourne avec `DEBUG = False`, et la documentation de l'API n'est publiée qu'en mode
développement. nginx ajoute les en-têtes de sécurité : CSP, `X-Frame-Options`, `nosniff`, `Referrer-Policy`,
`Permissions-Policy`, COOP et CORP. Seul nginx est exposé, la base de données ne l'est pas. ZAP, Checkov et Trivy
vérifient la configuration à chaque passage.

**Statut : couvert.** En revérifiant le staging le 19 décembre, j'ai constaté qu'il tournait avec les réglages
de développement (`DEBUG = True`) : la page d'erreur de Django et la documentation Swagger y étaient publiques.
Salma Essaoud l'a passé en réglages de production dans la nuit, et je l'ai revérifié le 20 décembre : 404 neutres,
Swagger masqué.

### A03. Chaîne d'approvisionnement logicielle

Nouvelle catégorie en 2025. Une seule dépendance compromise ou vulnérable peut suffire à compromettre toute
l'application. Mon workflow `sca.yml` lance pip-audit et npm audit à chaque pull request, et bloque la fusion en
cas de vulnérabilité connue. Il produit aussi un SBOM, l'inventaire de tous les composants. Dependabot propose les
mises à jour. Les actions GitHub sont épinglées par leur empreinte SHA, et non par un tag qu'on pourrait déplacer.
Le fichier `CODEOWNERS` impose la relecture de chaque changement par son propriétaire.

**Statut : couvert.**

### A04. Défaillances cryptographiques

Les rapports d'audit livrés aux clients sont chiffrés et authentifiés : une modification du fichier est détectée.
Les clés peuvent être changées sans réécrire les fichiers. Les webhooks sont signés en HMAC-SHA512. Les liens de
téléchargement ne sont stockés que sous forme hachée, et les mots de passe sont
hachés avec Argon2.

*Preuves :* `test_rapports.py` (dont `test_alteration_detectee`), `test_rotation_cles.py` et
`test_payments_signature.py`.

**Statut : couvert.** Le staging était servi en HTTP jusqu'au 25 décembre. Il est maintenant en HTTPS, avec un
certificat Let's Encrypt, et le port 80 ne sert qu'à rediriger vers HTTPS. Le scan ZAP du 26 décembre confirme
l'en-tête HSTS (`ZAP_RESULTATS.md`).

### A05. Injection

Nous utilisons uniquement l'ORM de Django, qui paramètre toutes les requêtes : la seule requête SQL
écrite à la main est une migration, sans donnée d'utilisateur, qui protège le journal d'audit. Les entrées sont validées strictement : le périmètre d'une commande, le type et la taille des fichiers
déposés, la forme du JSON. React échappe tout ce qu'il affiche. Semgrep et Bandit cherchent les motifs dangereux
dans le code.

ZAP a signalé une injection SQL sur la création de commande. Je l'ai rejouée à la main avec une condition vraie,
puis avec une condition fausse, et la réponse était identique : c'est un faux positif.

**Statut : couvert.**

### A06. Conception non sécurisée

Ce risque porte sur les failles de logique, que le meilleur code ne corrige pas si l'idée de départ est mauvaise.
C'est le rôle du modèle de menaces, écrit avant le code. Trois exemples de décisions de conception :

- le montant est toujours lu dans la commande, jamais dans la requête du navigateur ;
- un webhook signé ne suffit pas, le paiement est relu par l'API ;
- un compte ne peut pas enchaîner les paiements ni les commandes en attente (anti-fraude et quotas).

**Statut : couvert.**

### A07. Authentification défaillante

Ce sont les points de Hind, mais je les ai testés avec Burp, et c'est là que la campagne a trouvé les failles les
plus graves. Aujourd'hui :

- les mots de passe doivent être solides ;
- les connexions sont limitées, et un compte est verrouillé après 5 échecs ;
- le MFA est obligatoire pour les administrateurs ;
- le jeton d'accès dure 15 minutes, et le jeton de rafraîchissement change à chaque usage ;
- un compte désactivé perd son accès immédiatement.

*Preuves :* `test_auth.py`, `test_auth_mfa_verrouillage.py`, `test_mfa.py`, `test_reinitialisation.py` et
`test_admin_desactive_ne_peut_plus_rembourser`.

**Statut : couvert.** Les tests Burp 20, 20b et 23, rejoués le 20 décembre, confirment les corrections de la
PR 48 : `429` à la sixième tentative, pas de contournement par `X-Forwarded-For`, pas de jetons sans le code MFA.

### A08. Intégrité des logiciels et des données

Un webhook n'est accepté que s'il est signé, n'a jamais été traité et correspond à un paiement réel. Un rapport
dont un seul octet a changé est refusé à la lecture. Côté pipeline, les actions épinglées et la revue obligatoire
empêchent d'introduire du code non relu.

**Statut : couvert.**

### A09. Journalisation et alertes

Les actions sensibles sont inscrites au journal d'audit : connexions, paiements, remboursements, refus de
l'anti-fraude, téléchargements. Les journaux sont au format JSON, et les données sensibles y sont masquées. Les
métriques partent dans Prometheus, et Grafana déclenche une alerte en cas d'anomalie de paiement (plus de 3 échecs
en 15 minutes). J'ai écrit la procédure de réponse aux incidents et l'ai testée sur un scénario de bourrage
d'identifiants (`INCIDENT_SCENARIO_4.3.md`). Ce test a montré que les connexions bloquées par IP ne déclenchaient pas
d'alerte : Hind l'a corrigé le 26 décembre (PR 159).

**Statut : couvert.**

### A10. Mauvaise gestion des situations exceptionnelles

Nouvelle catégorie en 2025 : que se passe-t-il quand quelque chose tourne mal ? Chez nous :

- les erreurs renvoient un message neutre, sans trace technique (en production) ;
- si Hyperswitch est injoignable, le webhook reçoit 503 et Hyperswitch le renverra plus tard : aucun paiement
  n'est perdu ;
- une configuration de chiffrement invalide empêche le démarrage plutôt que de stocker des rapports en clair ;
- si Groq tombe, le chatbot et le tri IA affichent un message et continuent.

**Statut : couvert.** Un POST sans « / » final provoquait une erreur 500 (Z-4). Depuis le 20 décembre, il est
redirigé proprement (301).

Autre cas trouvé en refaisant un paiement dans le navigateur le 19 décembre (R-1) : Hyperswitch refuse de
rembourser un paiement fait avec le formulaire du SDK, car le type de carte n'a pas été enregistré. L'erreur est
bien gérée (message neutre pour l'administrateur, détail dans les journaux, rien n'est remboursé à tort), mais la
fonction ne marchait pas pour ces paiements. Cause : la table des BIN de Hyperswitch auto-hébergé était vide.
Corrigé par un script SQL qui déclare les BIN des cartes de test (PR 104).

---

## 2. Top 10 de la sécurité des API 2023

Beaucoup de points recoupent la liste web. Je détaille surtout ce qui est propre aux API.

**API1, accès à l'objet d'un autre (BOLA).** C'est l'équivalent de A01 pour une API : changer l'identifiant
dans l'URL pour lire l'objet d'un autre. Nos identifiants sont des UUID, impossibles à deviner. Surtout, la
requête est toujours filtrée par propriétaire. *Couvert* (`test_securite_bola_metier.py`, Burp tests 1 à 4).

**API2, authentification.** Voir A07. *Couvert.*

**API3, autorisation au niveau des propriétés.** Un client ne doit pas pouvoir envoyer `"prix": 1` ou
`"role": "admin"` dans sa requête, ni recevoir des champs internes dans les réponses. Ces champs sont refusés à
l'écriture et absents des réponses. *Couvert* (`test_champs_proteges_refuses_a_la_creation`,
`test_affectation_massive_refusee`, `test_client_ne_peut_pas_modifier_son_role`).

**API4, consommation de ressources sans limite.** Il y a des limites de débit pour les anonymes, les
utilisateurs connectés, la connexion, le chatbot et le webhook de paiement. Ce dernier a sa propre limite depuis
la PR 105 : la limite globale de 100 requêtes par jour aurait bloqué les vrais webhooks de Hyperswitch. Les listes sont paginées, la taille des fichiers est limitée,
et le nombre de commandes en attente est plafonné. *Couvert.*

**API5, autorisation au niveau des fonctions.** Un client ne peut appeler aucune fonction d'administration, et un
administrateur n'agit pas dans l'espace d'un client. *Couvert* (`test_client_refuse_sur_toutes_les_fonctions_admin`,
`test_admin_refuse_sur_l_espace_client`).

**API6, abus des flux métier sensibles.** Ce risque concerne l'abus d'une fonction légitime, sans aucune faille
technique : tester des cartes, rembourser deux fois, partager un lien de téléchargement. C'est là que se placent
l'anti-fraude, le verrou du remboursement et les liens de rapport à usage unique. *Couvert*
(`test_payments_antifraude.py`, `test_double_remboursement_refuse`, `test_lien_a_usage_unique`).

**API7, SSRF.** Le serveur n'appelle jamais une adresse fournie par l'utilisateur. Le seul identifiant externe
que nous utilisons pour un appel, le `payment_id`, est vérifié contre une liste blanche de caractères. *Couvert.*

**API8, mauvaise configuration.** Voir A02. Schemathesis vérifie en plus, à chaque pull request, que l'API respecte
son contrat. *Couvert* (staging en réglages de production depuis le 20 décembre).

**API9, inventaire des API.** Le schéma OpenAPI est généré automatiquement à partir du code, donc toujours à jour.
La documentation est cachée en production, et Schemathesis teste chaque route déclarée. *Couvert.*

**API10, consommation non sûre d'API tierces.** Nous ne faisons pas confiance aux réponses de nos fournisseurs. Une
réponse de Hyperswitch est revalidée : montant, devise et identifiant de commande au bon format. Une réponse de
Groq est filtrée avant d'être affichée. *Couvert.*

---

## 3. En résumé

| Risque | Statut | Ce qui reste à faire |
| --- | --- | --- |
| A01 Contrôle d'accès | Couvert | — |
| A02 Configuration | Couvert | — |
| A03 Chaîne d'approvisionnement | Couvert | — |
| A04 Cryptographie | Couvert | — |
| A05 Injection | Couvert | — |
| A06 Conception | Couvert | — |
| A07 Authentification | Couvert | — |
| A08 Intégrité | Couvert | — |
| A09 Journalisation | Couvert | — |
| A10 Situations exceptionnelles | Couvert | — |
| API1 à API10 | 10 couverts | — |
