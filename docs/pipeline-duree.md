# Durée de la pipeline — mesure ENF-Q05

Propriétaire : P4 — Salma Essaoud.
Mesure du 11 décembre 2026, sur la branche `main`.

## Exigence

Le cahier des charges (ENF-Q05) demande une pipeline complète en
moins de **15 minutes**, pour que les retours de sécurité restent
utiles aux développeuses pendant qu'elles travaillent.

## Méthode

Durées relevées dans GitHub Actions (API `actions/runs`,
branche `main`, runs terminés uniquement) : pour chaque workflow,
durée entre le démarrage du run et sa fin, sur les derniers runs
disponibles au 11 décembre 2026. Les workflows se lancent en
parallèle sur un même push, donc la durée ressentie par
l'équipe est celle du workflow le plus long, pas la somme.

## Résultats

| Workflow | Runs mesurés | Médiane | Maximum |
|---|---|---|---|
| CI (tests, lint, build Docker) | 10 | 2,4 min | 3,3 min |
| Trivy (images et dépendances) | 10 | 1,4 min | 1,7 min |
| Schemathesis (contrats API) | 10 | 1,1 min | 1,1 min |
| SAST (Semgrep, Bandit, ESLint) | 10 | 0,8 min | 1,0 min |
| Checkov (IaC et Dockerfiles) | 11 | 0,6 min | 0,8 min |
| SCA / SBOM | 11 | 0,5 min | 0,8 min |
| Secrets (Gitleaks) | 11 | 0,3 min | 0,4 min |
| CD — Déploiement staging | 2 | 0,1 min | 0,1 min |
| DAST — ZAP (hebdomadaire / manuel) | 2 | 2,0 min | 2,0 min |

Le CD staging est pour l'instant en avertissement tant que la VM
Azure n'existe pas (secrets absents) ; sa durée réelle de
déploiement sera remesurée quand le staging sera en ligne.

## Conclusion

- Durée ressentie sur un push `main` : environ **2 à 3 minutes**
  (workflow le plus long, la CI), très en dessous des 15 minutes
  d'ENF-Q05.
- Même en additionnant les médianes de tous les workflows de
  contrôle comme s'ils tournaient l'un après l'autre, on obtient
  environ 7 minutes, toujours sous le seuil.
- Le poste le plus long est la CI (tests pytest et build Docker) ;
  aucun workflow de sécurité ne dépasse 2 minutes en médiane.

ENF-Q05 est donc respectée avec une marge confortable. À
remesurer après la mise en ligne du staging (durée réelle du CD)
et avant la production.
