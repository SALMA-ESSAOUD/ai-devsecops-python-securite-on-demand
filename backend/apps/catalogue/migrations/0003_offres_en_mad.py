"""Offres en dirhams marocains (MAD), devise des paiements Hyperswitch (TP2).

Les prix initiaux en euros sont convertis (environ 10,8 MAD pour 1 €) et
arrondis. Seules les offres encore à leur prix d'origine sont modifiées :
un prix déjà changé par un administrateur est conservé.
"""
from django.db import migrations, models

# slug : (prix d'origine en centimes d'euro, nouveau prix en centimes de MAD)
CONVERSIONS = {
    "analyse-vulnerabilites": (60_000, 650_000),
    "audit-cloud": (180_000, 1_950_000),
    "surveillance-soc": (120_000, 1_300_000),
    "test-intrusion": (250_000, 2_700_000),
}


def vers_mad(apps, schema_editor):
    Offre = apps.get_model("catalogue", "Offre")
    for slug, (prix_eur, prix_mad) in CONVERSIONS.items():
        Offre.objects.filter(slug=slug, devise="eur", prix_centimes=prix_eur).update(
            devise="mad", prix_centimes=prix_mad
        )


def vers_eur(apps, schema_editor):
    Offre = apps.get_model("catalogue", "Offre")
    for slug, (prix_eur, prix_mad) in CONVERSIONS.items():
        Offre.objects.filter(slug=slug, devise="mad", prix_centimes=prix_mad).update(
            devise="eur", prix_centimes=prix_eur
        )


class Migration(migrations.Migration):

    dependencies = [
        ("catalogue", "0002_offres_initiales"),
    ]

    operations = [
        migrations.AlterField(
            model_name="offre",
            name="devise",
            field=models.CharField(default="mad", max_length=3),
        ),
        migrations.RunPython(vers_mad, vers_eur),
    ]
