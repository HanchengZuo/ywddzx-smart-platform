"""Pin existing report configurations to the reviewed checklist editions."""
from alembic import op

revision = '20261229_004'
down_revision = '20261229_003'
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE IF NOT EXISTS inspection_report_config_profiles (
            profile_key TEXT PRIMARY KEY,
            report_type TEXT NOT NULL,
            bindings JSONB NOT NULL,
            settings JSONB NOT NULL DEFAULT '{}'::jsonb,
            revision INTEGER NOT NULL DEFAULT 0,
            updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            updated_by_name TEXT NOT NULL DEFAULT '',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Resolve IDs locally once. Neither a new active version nor reusing a name
    # should silently move a configuration to another physical checklist.
    op.execute("""
        WITH manifest(kind, edition, name, number) AS (VALUES
            ('quality_measurement',1,'计量稽查检查表（现场）',1),
            ('quality_measurement',1,'计量稽查检查表（视频）',1),
            ('safety_quality',1,'质量安全环保检查表（视频）',1),
            ('safety_quality',1,'质量安全环保检查表（现场）',1),
            ('finance',1,'财务检查表（现场）',1),
            ('equipment_facilities',1,'设备设施检查表（现场）',1),
            ('non_oil',1,'非油合规性检查（团购）',1),
            ('non_oil',1,'非油检查表（现场）',1),
            ('on_site_service',1,'现场检查明细表（视频）',1),
            ('on_site_service',1,'现场检查明细表（现场）',1),
            ('on_site_service',2,'现场检查明细表（视频）',1),
            ('on_site_service',2,'现场检查明细表（现场）',2),
            ('on_site_service',3,'现场检查明细表（视频）',1),
            ('on_site_service',3,'现场检查明细表（现场）',3)
        ), resolved AS (
            SELECT kind, edition, jsonb_agg(jsonb_build_object(
                'table_id',t.id, 'table_name',m.name, 'version_id',v.id,
                'version_number',v.version_number,
                'fields',ARRAY(SELECT f->>'field_label' FROM jsonb_array_elements(v.fields) f)
            ) ORDER BY m.name) bindings
            FROM manifest m
            LEFT JOIN inspection_tables t ON REPLACE(t.table_name,'加油站','')=m.name
            LEFT JOIN inspection_checklist_versions v ON v.inspection_table_id=t.id
                AND v.version_number=m.number
            GROUP BY kind, edition
            HAVING count(v.id)=count(*) AND count(*)=count(DISTINCT m.name)
        )
        INSERT INTO inspection_report_config_profiles
            (profile_key,report_type,bindings,settings,revision,updated_by,updated_by_name,updated_at)
        SELECT kind||'-v'||edition,kind,bindings,COALESCE(s.settings,'{}'::jsonb),
            COALESCE(s.revision,0),s.updated_by,COALESCE(s.updated_by_name,''),
            COALESCE(s.updated_at,CURRENT_TIMESTAMP)
        FROM resolved LEFT JOIN inspection_report_service_settings s ON kind='on_site_service' AND s.id=1
        ON CONFLICT DO NOTHING
    """)


def downgrade():
    # Retain version-specific editorial work on rollback.
    pass
