"""Record when committed schedule edits last changed for notification coalescing."""
from alembic import op

revision = '20261204_001'
down_revision = '20261118_001'
branch_labels = None
depends_on = None


def upgrade():
    op.execute('''ALTER TABLE web_push_schedule_changes
      ADD COLUMN IF NOT EXISTS changed_at timestamptz NOT NULL DEFAULT now();
      ALTER TABLE web_push_schedule_changes ALTER COLUMN changed_at SET DEFAULT clock_timestamp();''')


def downgrade():
    op.execute('ALTER TABLE web_push_schedule_changes DROP COLUMN IF EXISTS changed_at')
