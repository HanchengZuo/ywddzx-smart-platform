"""Persist the shared Shanghai calendar timer and latest per-year results."""
from alembic import op

revision = '20261227_001'
down_revision = '20261226_001'
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE schedule_calendar_sync (
          id integer PRIMARY KEY CHECK (id=1),
          enabled boolean NOT NULL DEFAULT true,
          run_at time NOT NULL DEFAULT '02:00',
          auto_day date,
          checked_at timestamptz,
          manual boolean,
          results jsonb NOT NULL DEFAULT '{}'::jsonb
        );
        INSERT INTO schedule_calendar_sync(id) VALUES (1);
    """)


def downgrade():
    op.execute('DROP TABLE schedule_calendar_sync')
