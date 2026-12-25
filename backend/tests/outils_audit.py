"""Outil de test : vieillir des entrées du journal d'audit.

Le journal est en ajout seul (déclencheur PostgreSQL, migration audit 0003).
Seuls les tests, propriétaires de leur base, peuvent suspendre ce contrôle."""

from django.db import connection


def vieillir(entrees, created_at):
    """Change la date des entrées (queryset) malgré le déclencheur."""
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cursor.execute("ALTER TABLE audit_auditlog DISABLE TRIGGER audit_ajout_seul")
        try:
            entrees.update(created_at=created_at)
        finally:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cursor.execute(
                "ALTER TABLE audit_auditlog ENABLE TRIGGER audit_ajout_seul"
            )
