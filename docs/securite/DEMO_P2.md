# Script de démo : partie P2 (environ 6 minutes)

Autrice : Imane Arrach (P2). À préparer la veille : la stack locale avec Hyperswitch (`PAIEMENT_HYPERSWITCH.md`,
section 5), un compte client et un compte admin de test, Burp ouvert sur le proxy, et GitHub ouvert sur le dépôt
(connecté, pour voir les résumés des jobs).

| Temps | Ce que je montre | Ce que je dis | Si ça ne marche pas |
| --- | --- | --- | --- |
| 0:00 | `THREAT_MODEL.md`, une ligne (T20 ou T23) puis la même dans `TRACEABILITY.md` | « Chaque menace a une contre-mesure et un test. 22 sur 27 sont couvertes par un test automatisé. » | Capture du tableau dans `RAPPORT_P2.md` |
| 0:45 | Paiement d'une commande avec une carte de test, puis le reçu | « La carte est saisie dans l'iframe de Hyperswitch : elle ne touche jamais notre serveur. Le montant vient de la commande, pas du navigateur. » | Captures de la campagne paiement |
| 1:45 | Burp Repeater : le webhook rejoué avec le corps modifié → 400 | « Le webhook est signé en HMAC-SHA512. Un octet changé, et il est refusé. Même signé, le paiement est relu chez Hyperswitch avant la livraison. » | `campagne-paiement/captures/test16-webhook-corps-modifie.jpg` |
| 2:30 | Remboursement par l'admin, puis la même requête une seconde fois → 409 | « Seul un admin rembourse, une seule fois, et c'est journalisé. » | `campagne-paiement/captures/test41-reponse-409.jpg` |
| 3:00 | Onze créations de paiement d'affilée (script ou Repeater) → la 11e reçoit 429 | « Hyperswitch bloque une carte. Notre anti-fraude bloque le compte, même si le fraudeur change de carte ou d'IP. » | `test_payments_antifraude.py` en CI |
| 3:40 | Chatbot : une injection de prompt est refusée | « Le chatbot est contrôlé en entrée et en sortie. Après 5 refus, l'utilisateur est bloqué une heure. » | `captures/pr95-chatbot.png` |
| 4:20 | GitHub : une PR avec ses 21 vérifications et le commentaire de revue IA | « Chaque PR passe SAST, SCA, secrets, Trivy, Schemathesis et une revue IA. » | `captures/pr102-verifications.png`, `captures/pr102-revue-ia.png` |
| 5:10 | Résumé du job ZAP : le tri des alertes par l'IA | « L'IA trie les alertes de ZAP. Elle a repéré un faux positif, mais elle a aussi proposé un réglage qui aurait cassé le paiement : elle aide, l'humain décide. » | `captures/tri-ia-zap-staging.png` |
| 5:50 | Conclusion | « Ma partie : un paiement sans donnée de carte chez nous, testé par la CI, par ZAP et par Burp, et une IA encadrée. » | |

## Questions probables du jury

| Question | Réponse courte |
| --- | --- |
| Pourquoi ne pas faire confiance au webhook signé ? | Une clé de signature peut fuir. Le paiement est donc relu par l'API avant la livraison (T19). |
| Que se passe-t-il si Hyperswitch tombe ? | La création renvoie 503. Le webhook reçoit 503, et Hyperswitch le renverra plus tard (T24). |
| L'IA peut-elle laisser passer une faille ? | Non, car elle ne bloque et ne débloque rien. Les portes restent pip-audit, ZAP et la revue humaine. |
| Quelles données partent chez Groq ? | Pour le tri : le nom, le risque et le chemin des alertes, sans preuve, paramètre ni hôte. Pour la revue : le diff de la PR. Aucun secret n'est dans le code : Gitleaks le vérifie à chaque PR. |
| Quelle est la limite principale ? | Le staging est servi en HTTP. En production, HTTPS et HSTS sont obligatoires. |
