"""
Crée la table du cache partagé (settings.CACHES, DatabaseCache).

``createcachetable`` n'est pas lancé par ``migrate`` : cette migration le fait,
pour que la table existe partout (conteneurs, CI, base de test) sans modifier
la commande de démarrage.
"""
from django.core.management import call_command
from django.db import migrations


def creer_table_cache(apps, schema_editor):
    call_command(
        "createcachetable", database=schema_editor.connection.alias, verbosity=0
    )


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]

    operations = [
        migrations.RunPython(creer_table_cache, migrations.RunPython.noop),
    ]
