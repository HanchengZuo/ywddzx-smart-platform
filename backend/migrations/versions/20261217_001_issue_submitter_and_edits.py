"""Separate submission from assignment and record issue edit deltas."""
from alembic import op

revision = "20261217_001"
down_revision = "20261211_001"
branch_labels = None
depends_on = None


# Replace only the edit branch, preserving audit, appeal and reset behavior.
OLD_EDIT = """ELSIF (NEW.description, NEW.standard_id, NEW.internal_standard_id, NEW.photo_path, NEW.inspector_id)
             IS DISTINCT FROM (OLD.description, OLD.standard_id, OLD.internal_standard_id, OLD.photo_path, OLD.inspector_id) THEN
            kind := 'issue_updated'; target := NEW.status; detail := '问题内容、规范、照片或检查人信息已修改。';"""

NEW_EDIT = """ELSIF current_setting('app.issue_edit', true) = NEW.id::text OR
             (NEW.description, NEW.standard_id, NEW.internal_standard_id, NEW.photo_path, NEW.inspector_id)
             IS DISTINCT FROM (OLD.description, OLD.standard_id, OLD.internal_standard_id, OLD.photo_path, OLD.inspector_id) THEN
            PERFORM log_issue_edit(OLD, NEW, actor);
            RETURN NEW;"""


def replace_edit_branch(before, after):
    op.execute(f"""
        DO $migration$
        DECLARE definition text; original text := $old${before}$old$; replacement text := $new${after}$new$;
        BEGIN
          SELECT pg_get_functiondef('log_issue_lifecycle()'::regprocedure) INTO definition;
          IF strpos(definition, replacement) = 0 THEN
            IF strpos(definition, original) = 0 THEN
              RAISE EXCEPTION 'Unexpected issue lifecycle definition';
            END IF;
            EXECUTE replace(definition, original, replacement);
          END IF;
        END; $migration$;
    """)


def upgrade():
    op.execute("""
        UPDATE role_permissions SET is_allowed=false
        WHERE role NOT IN ('root','supervisor_manager') AND is_allowed
          AND permission_key IN ('edit_inspection_issues','delete_inspection_issues',
                                 'audit_inspection_issues','change_issue_inspector');
        DELETE FROM user_permissions p USING users u
        WHERE p.user_id=u.id AND u.role NOT IN ('root','supervisor_manager') AND p.is_allowed
          AND p.permission_key IN ('edit_inspection_issues','delete_inspection_issues',
                                   'audit_inspection_issues','change_issue_inspector');

        ALTER TABLE issues ADD COLUMN IF NOT EXISTS submitted_by integer;
        ALTER TABLE inspection_highlights ADD COLUMN IF NOT EXISTS submitted_by integer;
        ALTER TABLE inspection_issue_flow_history ADD COLUMN IF NOT EXISTS edit_changes jsonb;

        -- Legacy rows without other evidence retain the inspector until first reassignment.
        UPDATE issues i SET submitted_by=h.actor_user_id FROM (
          SELECT DISTINCT ON (issue_id) issue_id,actor_user_id FROM inspection_issue_flow_history
          WHERE action_type='issue_created' AND actor_user_id IS NOT NULL ORDER BY issue_id,id
        ) h WHERE i.id=h.issue_id AND i.submitted_by IS NULL AND i.inspector_id IS DISTINCT FROM h.actor_user_id;
        UPDATE inspection_highlights i SET submitted_by=h.original_id FROM (
          SELECT DISTINCT ON (highlight_id) highlight_id,
                 substring(note FROM '检查人ID ([0-9]+) →')::integer AS original_id
          FROM inspection_highlight_audits WHERE note ~ '^编辑亮点内容；检查人ID [0-9]+ →'
          ORDER BY highlight_id,id
        ) h WHERE i.id=h.highlight_id AND i.submitted_by IS NULL;

        CREATE OR REPLACE FUNCTION preserve_inspection_submitter() RETURNS trigger AS $$
        BEGIN
          IF TG_OP='INSERT' THEN
            NEW.submitted_by := COALESCE(NEW.submitted_by, NEW.inspector_id);
          ELSE
            NEW.submitted_by := COALESCE(OLD.submitted_by, OLD.inspector_id);
          END IF;
          RETURN NEW;
        END; $$ LANGUAGE plpgsql;
        DROP TRIGGER IF EXISTS issue_submitter ON issues;
        CREATE TRIGGER issue_submitter BEFORE INSERT OR UPDATE OF inspector_id ON issues
          FOR EACH ROW EXECUTE FUNCTION preserve_inspection_submitter();
        DROP TRIGGER IF EXISTS highlight_submitter ON inspection_highlights;
        CREATE TRIGGER highlight_submitter BEFORE INSERT OR UPDATE OF inspector_id ON inspection_highlights
          FOR EACH ROW EXECUTE FUNCTION preserve_inspection_submitter();

        CREATE OR REPLACE FUNCTION log_issue_edit(previous issues, updated issues, actor integer)
        RETURNS void AS $$
        DECLARE changes jsonb; old_data jsonb := to_jsonb(previous); new_data jsonb := to_jsonb(updated);
        BEGIN
          SELECT jsonb_object_agg(field, jsonb_build_array(old_data->field, new_data->field))
          INTO changes FROM unnest(ARRAY['description','standard_id','internal_standard_id','inspector_id',
            'status','rectification_result','rectification_note','review_result','review_note']) AS field
          WHERE old_data->field IS DISTINCT FROM new_data->field;
          IF previous.photo_path IS DISTINCT FROM updated.photo_path THEN
            changes := COALESCE(changes, '{}'::jsonb) || jsonb_build_object('photo',
              CASE WHEN COALESCE(previous.photo_path,'')='' THEN '新增'
                   WHEN COALESCE(updated.photo_path,'')='' THEN '移除' ELSE '更换' END);
          END IF;
          IF changes IS NULL THEN RETURN; END IF;
          INSERT INTO inspection_issue_flow_history
            (issue_id,action_type,from_status,to_status,edit_changes,actor_user_id,actor_username,actor_name,actor_role)
          SELECT updated.id,'issue_updated',
            CASE WHEN changes ? 'status' THEN previous.status END,
            updated.status,
            changes,u.id,u.username,u.real_name,u.role
          FROM (SELECT 1) x LEFT JOIN users u ON u.id=actor;
        END; $$ LANGUAGE plpgsql;
    """)
    replace_edit_branch(OLD_EDIT, NEW_EDIT)


def downgrade():
    replace_edit_branch(NEW_EDIT, OLD_EDIT)
    op.execute("""
        DROP FUNCTION IF EXISTS log_issue_edit(issues,issues,integer);
        DROP TRIGGER IF EXISTS issue_submitter ON issues;
        DROP TRIGGER IF EXISTS highlight_submitter ON inspection_highlights;
        DROP FUNCTION IF EXISTS preserve_inspection_submitter();
    """)
    # Retain attribution and evidence; never grant revoked permissions on downgrade.
