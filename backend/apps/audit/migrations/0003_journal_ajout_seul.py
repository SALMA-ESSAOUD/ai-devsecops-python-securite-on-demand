"""Journal d'audit en ajout seul, imposé par PostgreSQL (ASVS 7.3.3).

Autorisés : l'ajout, l'anonymisation de l'acteur quand son compte est supprimé
(SET_NULL) et la purge des entrées de plus de 30 jours (minimum de
``purger_journal_audit``). Tout autre UPDATE ou DELETE échoue, même par l'ORM.

Limite : le propriétaire de la table peut désactiver le déclencheur. La
protection complète demande un compte SQL séparé ou une copie des journaux hors
de la machine.
"""
from django.db import migrations

CREER = """
CREATE FUNCTION audit_ajout_seul() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.created_at < now() - interval '30 days' THEN
            RETURN OLD;
        END IF;
    ELSIF NEW.actor_id IS NULL
        AND to_jsonb(NEW) - 'actor_id' = to_jsonb(OLD) - 'actor_id' THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'journal d''audit en ajout seul : % refusé', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END $$;
CREATE TRIGGER audit_ajout_seul BEFORE UPDATE OR DELETE ON audit_auditlog
    FOR EACH ROW EXECUTE FUNCTION audit_ajout_seul();
"""

SUPPRIMER = """
DROP TRIGGER audit_ajout_seul ON audit_auditlog;
DROP FUNCTION audit_ajout_seul();
"""


class Migration(migrations.Migration):
    dependencies = [("audit", "0002_table_cache_partage")]

    operations = [migrations.RunSQL(CREER, SUPPRIMER)]
