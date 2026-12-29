"""Reserve standards that have been used even after issue deletion or reassignment."""
from alembic import op

revision = '20261229_002'
down_revision = '20261229_001'
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE used_issue_standard_ids (standard_id BIGINT PRIMARY KEY);
        CREATE FUNCTION remember_issue_standard_id() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP <> 'INSERT' THEN
                INSERT INTO used_issue_standard_ids SELECT OLD.standard_id WHERE OLD.standard_id IS NOT NULL
                  ON CONFLICT DO NOTHING;
            END IF;
            IF TG_OP <> 'DELETE' THEN
                INSERT INTO used_issue_standard_ids SELECT NEW.standard_id WHERE NEW.standard_id IS NOT NULL
                  ON CONFLICT DO NOTHING;
            END IF;
            RETURN NULL;
        END $$;
        CREATE TRIGGER remember_issue_standard AFTER INSERT OR DELETE OR UPDATE OF standard_id ON issues
            FOR EACH ROW EXECUTE FUNCTION remember_issue_standard_id();
        INSERT INTO used_issue_standard_ids SELECT DISTINCT standard_id FROM issues WHERE standard_id IS NOT NULL
            ON CONFLICT DO NOTHING;
    """)


def downgrade():
    op.execute("""
        DROP TRIGGER remember_issue_standard ON issues;
        DROP FUNCTION remember_issue_standard_id();
        DROP TABLE used_issue_standard_ids;
    """)
