"""Remember explicit inspection registration choices per account."""
from alembic import op

revision = '20261231_001'
down_revision = '20261229_005'
branch_labels = depends_on = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE inspection_registration_preferences (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            registration_mode TEXT NOT NULL DEFAULT 'offline'
                CHECK (registration_mode IN ('offline', 'online', 'highlight', 'panorama')),
            reference_mode TEXT NOT NULL DEFAULT 'manual'
                CHECK (reference_mode IN ('manual', 'ai'))
        )
    """)


def downgrade():
    op.drop_table('inspection_registration_preferences')
