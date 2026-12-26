"""Use account IDs for availability, retaining original names and unmatched history."""
from alembic import op

revision = "20261226_001"
down_revision = "20261225_001"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE users ADD COLUMN participates_in_scheduling boolean NOT NULL DEFAULT false;
        ALTER TABLE staff_availability ADD COLUMN user_id integer REFERENCES users(id) ON DELETE SET NULL;
        ALTER TABLE staff_availability_events ADD COLUMN user_id integer REFERENCES users(id) ON DELETE SET NULL;
        CREATE TEMP TABLE prior_staff ON COMMIT DROP AS
          SELECT trim(real_name) AS name, min(id) AS uid FROM users
          WHERE role IN ('supervisor_manager','supervisor') AND coalesce(account_status,'active')='active'
            AND trim(real_name)<>''
          GROUP BY trim(real_name) HAVING count(*)=1;
        UPDATE staff_availability a SET user_id=p.uid FROM prior_staff p WHERE a.person_name=p.name;
        UPDATE staff_availability_events e SET user_id=p.uid FROM prior_staff p WHERE e.person_name=p.name;
        UPDATE users SET participates_in_scheduling=true
          WHERE id IN (SELECT user_id FROM staff_availability WHERE user_id IS NOT NULL);
        ALTER TABLE staff_availability DROP CONSTRAINT staff_availability_pkey;
        ALTER TABLE staff_availability ADD COLUMN availability_id bigserial PRIMARY KEY,
            ADD UNIQUE (user_id,day);
    """)


def downgrade():
    # A duplicate name/day must stop rollback rather than discard either person's record.
    op.execute("""
        ALTER TABLE staff_availability DROP COLUMN availability_id, DROP COLUMN user_id;
        ALTER TABLE staff_availability ADD PRIMARY KEY(person_name,day);
        ALTER TABLE staff_availability_events DROP COLUMN user_id;
        ALTER TABLE users DROP COLUMN participates_in_scheduling;
    """)
