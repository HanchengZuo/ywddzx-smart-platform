"""Retire internal standards permanently when any external dependency retires."""
from alembic import op

revision = '20261224_002'
down_revision = '20261224_001'
branch_labels = None
depends_on = None


def upgrade():
    # Reconcile existing links, then react in the same transaction as the source change.
    op.execute("""
        CREATE FUNCTION archive_unavailable_internal() RETURNS void LANGUAGE sql AS $$
            UPDATE inspection_internal_standards i SET is_active=false, updated_at=CURRENT_TIMESTAMP
            WHERE i.is_active AND EXISTS (
                SELECT 1 FROM inspection_internal_standard_links l
                LEFT JOIN checklist_standard_registry r ON r.standard_id=l.external_standard_id
                LEFT JOIN inspection_tables t ON t.id=r.inspection_table_id
                LEFT JOIN external_standard_status s ON s.standard_id=l.external_standard_id
                WHERE l.internal_standard_id=i.id AND (
                    r.is_deleted OR t.is_active IS NOT TRUE OR s.is_active IS FALSE
                    OR r.checklist_version_id IS DISTINCT FROM t.active_version_id
                )
            );
        $$;
        CREATE FUNCTION on_external_retirement() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM archive_unavailable_internal();
            RETURN NULL;
        END $$;
        CREATE TRIGGER archive_after_version_change
            AFTER UPDATE OF active_version_id,is_active ON inspection_tables
            FOR EACH STATEMENT EXECUTE FUNCTION on_external_retirement();
        CREATE TRIGGER archive_after_external_change
            AFTER INSERT OR UPDATE OF is_active ON external_standard_status
            FOR EACH STATEMENT EXECUTE FUNCTION on_external_retirement();
        CREATE TRIGGER archive_after_registry_change
            AFTER DELETE OR UPDATE OF is_deleted,checklist_version_id ON checklist_standard_registry
            FOR EACH STATEMENT EXECUTE FUNCTION on_external_retirement();
        SELECT archive_unavailable_internal();

        CREATE FUNCTION protect_archived_internal() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION '已封存的内部规范不可修改、删除或重新启用';
        END $$;
        CREATE TRIGGER protect_archived_internal
            BEFORE UPDATE OR DELETE ON inspection_internal_standards
            FOR EACH ROW WHEN (OLD.is_active IS FALSE) EXECUTE FUNCTION protect_archived_internal();
    """)


def downgrade():
    # Do not reactivate historical records on downgrade.
    op.execute("""
        DROP TRIGGER protect_archived_internal ON inspection_internal_standards;
        DROP FUNCTION protect_archived_internal();
        DROP TRIGGER archive_after_registry_change ON checklist_standard_registry;
        DROP TRIGGER archive_after_external_change ON external_standard_status;
        DROP TRIGGER archive_after_version_change ON inspection_tables;
        DROP FUNCTION on_external_retirement();
        DROP FUNCTION archive_unavailable_internal();
    """)
