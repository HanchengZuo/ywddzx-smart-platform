"""Pausing a whole checklist must not permanently retire its internal standards."""
from alembic import op

revision = '20261228_001'
down_revision = '20261227_001'
branch_labels = None
depends_on = None


def _install(archive_paused):
    # The function scans all links even when a different checklist changes.
    unavailable = "t.is_active IS NOT TRUE" if archive_paused else "t.id IS NULL"
    op.execute(f"""
        CREATE OR REPLACE FUNCTION archive_unavailable_internal() RETURNS void LANGUAGE sql AS $$
            UPDATE inspection_internal_standards i SET is_active=false, updated_at=CURRENT_TIMESTAMP
            WHERE i.is_active AND EXISTS (
                SELECT 1 FROM inspection_internal_standard_links l
                LEFT JOIN checklist_standard_registry r ON r.standard_id=l.external_standard_id
                LEFT JOIN inspection_tables t ON t.id=r.inspection_table_id
                LEFT JOIN external_standard_status s ON s.standard_id=l.external_standard_id
                WHERE l.internal_standard_id=i.id AND (
                    r.is_deleted OR {unavailable} OR s.is_active IS FALSE
                    OR r.checklist_version_id IS DISTINCT FROM t.active_version_id
                )
            );
        $$;
    """)


def upgrade():
    _install(False)


def downgrade():
    _install(True)
