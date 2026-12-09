# Rapport de campagne Burp Suite — SecOnDemand (Tâche 4.2)

> **Version :** 1.0 — À compléter après la campagne  
> **Date de la campagne :** ___________  
> **Testeur :** P2 (Imane Arrach)  
> **Environnement :** ☐ Local (`localhost:8080`) ☐ Staging (URL : _________)  
> **Version de l'appli :** commit `___________`

---

## 1. Résumé exécutif

| Catégorie | Critique | Élevé | Moyen | Faible | Info |
|-----------|:--------:|:-----:|:-----:|:------:|:----:|
| Autorisation | | | | | |
| Paiement | | | | | |
| Authentification | | | | | |
| **Total** | | | | | |

**Verdict global :** ☐ Conforme ☐ Non-conformités mineures ☐ Non-conformités bloquantes

---

## 2. Résultats détaillés

### 2.1 BOLA / IDOR

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 1 | GET commande d'un autre client | | ☐ Oui ☐ Non | |
| 2 | GET reçu d'un autre client | | ☐ Oui ☐ Non | |
| 3 | POST PaymentIntent sur commande d'un autre | | ☐ Oui ☐ Non | |
| 4 | Liste commandes filtrée par user | | ☐ Oui ☐ Non | |
| 5 | GET rapport d'un autre client | | ☐ Oui ☐ Non | |

### 2.2 Escalade de privilège

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 6 | GET admin/commandes/ avec token client | | ☐ Oui ☐ Non | |
| 7 | PATCH admin/commandes/ avec token client | | ☐ Oui ☐ Non | |
| 8 | GET audit/ avec token client | | ☐ Oui ☐ Non | |
| 9 | POST rapport admin avec token client | | ☐ Oui ☐ Non | |

### 2.3 Manipulation du montant

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 10 | Injection montant dans PaymentIntent | | ☐ Oui ☐ Non | |
| 11 | Injection montant dans création commande | | ☐ Oui ☐ Non | |

### 2.4 Falsification d'état

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 12 | PATCH etat=payee par client | | ☐ Oui ☐ Non | |
| 13 | PUT etat=livree par client | | ☐ Oui ☐ Non | |

### 2.5 Webhook Stripe

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 14 | Webhook sans signature | | ☐ Oui ☐ Non | |
| 15 | Webhook avec signature invalide | | ☐ Oui ☐ Non | |
| 16 | Webhook avec payload modifié | | ☐ Oui ☐ Non | |
| 17 | Rejeu du même event_id | | ☐ Oui ☐ Non | |

### 2.6 Authentification

| Test # | Description | Résultat | Conforme | Observation |
|--------|-------------|----------|----------|-------------|
| 18 | GET reçus sans token | | ☐ Oui ☐ Non | |
| 19 | GET reçu/{id} sans token | | ☐ Oui ☐ Non | |
| 20 | Rate limiting 6ème tentative | | ☐ Oui ☐ Non | |
| 21 | GET commandes sans token | | ☐ Oui ☐ Non | |
| 22 | POST chat sans token | | ☐ Oui ☐ Non | |

---

## 3. Vulnérabilités identifiées

> Remplir si des non-conformités ont été trouvées.

### Vuln-01 : [Titre]

| Champ | Valeur |
|-------|--------|
| **Sévérité** | Critique / Élevé / Moyen / Faible |
| **Test #** | |
| **Endpoint** | |
| **Description** | |
| **Preuve** | (screenshot ou requête Burp) |
| **Menace STRIDE** | T__ |
| **Recommandation** | |
| **Statut** | Ouvert / Corrigé |

---

## 4. Actions correctives

| Vuln | Action | Responsable | Délai | Issue GitHub |
|------|--------|-------------|-------|--------------|
| | | | | |

---

## 5. Conclusion

Campagne réalisée le ___________. 

**Prochaine étape :** ☐ 4.3 Scénario incident ☐ 4.4 Démonstration d'efficacité
