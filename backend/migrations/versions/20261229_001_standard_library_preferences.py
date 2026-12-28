"""Remember the read-only standards library perspective per account."""
from alembic import op

revision = '20261229_001'
down_revision = '20261228_001'
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE standard_library_preferences (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            view_mode TEXT NOT NULL CHECK (view_mode IN ('internal', 'external'))
        )
    """)


def downgrade():
    op.drop_table('standard_library_preferences')
