"""Distinguish provider request receipts from feature and legacy logs."""
from alembic import op

revision = "20261211_001"
down_revision = "20261208_002"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE ai_usage_logs
            ADD COLUMN IF NOT EXISTS record_kind TEXT NOT NULL DEFAULT 'legacy',
            ADD COLUMN IF NOT EXISTS usage_details JSONB,
            ALTER COLUMN input_cost_est TYPE NUMERIC(18, 10),
            ALTER COLUMN output_cost_est TYPE NUMERIC(18, 10),
            ALTER COLUMN total_cost_est TYPE NUMERIC(18, 10)
    """)


def downgrade():
    # Keep newer receipts and their precision available after an application rollback.
    pass
