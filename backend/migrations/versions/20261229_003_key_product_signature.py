"""Identify the product list used by AI and local fallback classifications."""
from alembic import op

revision = '20261229_003'
down_revision = '20261229_002'
branch_labels = depends_on = None


def upgrade():
    op.execute("""ALTER TABLE inspection_report_non_oil_key_issue_classifications
        ADD COLUMN product_signature text NOT NULL DEFAULT ''""")


def downgrade():
    op.execute("""ALTER TABLE inspection_report_non_oil_key_issue_classifications
        DROP COLUMN product_signature""")
