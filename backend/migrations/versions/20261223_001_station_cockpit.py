"""Enable the station cockpit once; leave individual overrides intact."""
from alembic import op

revision = '20261223_001'
down_revision = '20261218_001'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""INSERT INTO role_permissions(role, permission_key, is_allowed)
                  VALUES ('station_manager', 'view_operations_overview', TRUE)
                  ON CONFLICT (role, permission_key) DO UPDATE
                  SET is_allowed=TRUE, updated_by=NULL, updated_at=CURRENT_TIMESTAMP
                  WHERE NOT role_permissions.is_allowed""")


def downgrade():
    op.execute("""UPDATE role_permissions SET is_allowed=FALSE, updated_at=CURRENT_TIMESTAMP
                  WHERE role='station_manager' AND permission_key='view_operations_overview'
                  AND updated_by IS NULL""")
