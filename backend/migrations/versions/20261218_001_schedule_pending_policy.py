"""Control carry-over in the personal and team inspection inboxes."""
from pathlib import Path

from alembic import op

revision = '20261218_001'
down_revision = '20261217_001'
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[2] / 'db/init/591_schedule_pending_policy.sql').read_text())


def downgrade():
    op.execute('DROP TABLE inspection_schedule_pending_policy')
