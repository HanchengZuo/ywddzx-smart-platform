"""Optional checklist responsibilities, independent of account access grants."""
from alembic import op

revision = '20270101_002'
down_revision = '20270101_001'
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE workbench_responsibilities (
            manager_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            table_id INTEGER NOT NULL REFERENCES inspection_tables(id) ON DELETE CASCADE,
            assigned_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            assigned_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (manager_id, table_id)
        )
    """)


def downgrade():
    op.drop_table('workbench_responsibilities')
