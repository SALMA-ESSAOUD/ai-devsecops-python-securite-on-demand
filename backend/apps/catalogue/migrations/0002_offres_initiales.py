"""
Données initiales du catalogue (EF-07) : quatre prestations fictives.

Ces offres servent au développement, aux tests DAST et à la démonstration.
Les prix sont fixés ici, côté serveur ; aucune API client ne peut les écrire.
La migration est idempotente (get_or_create sur le slug) et son retour
arrière ne supprime rien : des commandes peuvent référencer ces offres.
"""
from django.db import migrations

OFFRES = [
    {
        "slug": "analyse-vulnerabilites",
        "intitule": "Analyse de vulnérabilités",
        "description": (
            "Analyse automatisée et revue manuelle des vulnérabilités "
            "d'un périmètre déclaré, avec rapport priorisé."
        ),
        "prix_centimes": 60_000,
        "duree_jours": 5,
    },
    {
        "slug": "audit-cloud",
        "intitule": "Audit de configuration cloud",
        "description": (
            "Revue de la configuration d'un environnement cloud "
            "(identités, réseau, stockage, journalisation) selon les "
            "bonnes pratiques CIS."
        ),
        "prix_centimes": 180_000,
        "duree_jours": 10,
    },
    {
        "slug": "surveillance-soc",
        "intitule": "Surveillance SOC (30 jours)",
        "description": (
            "Surveillance des journaux de sécurité, détection et "
            "qualification des alertes pendant 30 jours."
        ),
        "prix_centimes": 120_000,
        "duree_jours": 30,
    },
    {
        "slug": "test-intrusion",
        "intitule": "Test d'intrusion applicatif",
        "description": (
            "Test d'intrusion d'une application web selon l'OWASP WSTG, "
            "avec rapport détaillé et recommandations de correction."
        ),
        "prix_centimes": 250_000,
        "duree_jours": 15,
    },
]


def creer_offres(apps, schema_editor):
    Offre = apps.get_model("catalogue", "Offre")
    for donnees in OFFRES:
        slug = donnees["slug"]
        valeurs = {k: v for k, v in donnees.items() if k != "slug"}
        Offre.objects.get_or_create(slug=slug, defaults=valeurs)


class Migration(migrations.Migration):

    dependencies = [
        ("catalogue", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(creer_offres, migrations.RunPython.noop),
    ]
