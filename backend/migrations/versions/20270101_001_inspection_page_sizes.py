"""Per-account page sizes for inspection lists."""
from alembic import op

revision = '20270101_001'
down_revision = '20261231_001'
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE inspection_page_sizes (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            list_key TEXT NOT NULL,
            page_size INTEGER NOT NULL CHECK (page_size IN (5, 10, 20, 50, 100)),
            PRIMARY KEY (user_id, list_key)
        )
    """)


def downgrade():
    op.drop_table('inspection_page_sizes')
