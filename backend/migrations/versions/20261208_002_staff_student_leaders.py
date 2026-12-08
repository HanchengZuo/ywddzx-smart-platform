"""Persist student field-team qualifications independently of account roles."""
from pathlib import Path

from alembic import op

revision = '20261208_002'
down_revision = '20261208_001'
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[2] / 'db/init/595_staff_student_leaders.sql').read_text())


def downgrade():
    op.execute('DROP TABLE staff_student_leader_events; ALTER TABLE users DROP COLUMN staff_student_leader')
