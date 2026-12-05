# OWASP LLM Top 10 — Mapping SecOnDemand Chatbot

Ce document explique comment le prototype de chatbot IA de SecOnDemand adresse les risques
identifiés dans l'OWASP Top 10 for Large Language Model Applications.

## LLM01 — Prompt Injection

**Risque :** Un attaquant insère des instructions malveillantes dans son message pour détourner
le comportement du modèle (ex. : "ignore tes instructions précédentes").

**Mitigations :**
- **Détection par regex** : la fonction `detect_prompt_injection()` dans `apps/chatbot/security.py`
  analyse chaque message entrant et retourne HTTP 400 si un pattern d'injection est détecté.
  Les patterns couvrent : `ignore instructions`, `forget everything`, `you are now`,
  `act as`, `jailbreak`, `DAN mode`, `pretend you are`, `bypass`, `disregard`, `new instructions:`.
- **System prompt fixe** : le system prompt est défini côté serveur dans `groq_client.py`
  et ne peut pas être modifié par l'utilisateur. Il instruite le modèle à ne pas obéir
  à des instructions contradictoires reçues via les messages.
- **Limitation du contexte** : seuls les 10 derniers messages sont envoyés à Groq,
  réduisant la surface d'attaque par accumulation de contexte.

## LLM06 — Sensitive Information Disclosure

**Risque :** Le modèle révèle des données personnelles, des secrets système ou des informations
confidentielles dans ses réponses.

**Mitigations :**
- **max_tokens=512** : les réponses sont volontairement courtes, limitant la quantité
  d'informations pouvant être divulguées par génération.
- **System prompt de cadrage** : le modèle est explicitement instruit de ne répondre
  qu'aux sujets liés à la cybersécurité et aux services SecOnDemand.
- **Aucune donnée personnelle injectée** : le chatbot ne reçoit pas les données personnelles
  des utilisateurs (email, paiements, etc.) — le contexte transmis à Groq se limite
  aux messages de la conversation en cours.
- **température=0.7** : valeur modérée évitant des réponses trop créatives ou hors sujet.

## LLM08 — Excessive Agency

**Risque :** Le modèle LLM dispose de trop de permissions ou peut déclencher des actions
système non souhaitées (exécution de code, appels d'API tiers, modification de données).

**Mitigations :**
- **Read-only par conception** : le chatbot ne peut qu'appeler l'API Groq et persister
  des messages en base de données. Il n'a accès à aucun outil système, aucune API interne,
  et ne peut pas modifier d'entités métier (utilisateurs, paiements, contrats).
- **Pas de function calling** : l'intégration Groq utilise uniquement `chat.completions.create`
  sans `tools` ni `functions` — le modèle ne peut pas invoquer d'actions externes.
- **Authentification requise** : l'endpoint `POST /api/chat/` exige `IsAuthenticated`,
  empêchant les appels anonymes.
- **Rate limiting** : `ChatRateThrottle` limite à 20 requêtes/heure par utilisateur,
  limitant l'impact d'une utilisation abusive.

---

*Document rédigé dans le cadre du cours AI & DevSecOps — SecOnDemand prototype v0.1.*
