"""Configure checklist exceptions to station-wide scheduling locks."""
from pathlib import Path

from alembic import op

revision = '20261208_001'
down_revision = '20261204_001'
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[2] / 'db/init/590_schedule_lock_policy.sql').read_text())


def downgrade():
    op.execute('DROP TABLE inspection_schedule_lock_events, inspection_schedule_lock_policy')
