"""Exercise real report eligibility and migration SQL in an isolated PostgreSQL schema."""
import importlib
import os
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import patch

import psycopg2
from psycopg2.extras import RealDictCursor

import app
import report_profiles
from service_report_analysis import load_settings, save_settings


@unittest.skipUnless(os.environ.get('REPORT_AI_MEMORY_TEST_DSN'), 'requires isolated test PostgreSQL')
class ProfileTests(unittest.TestCase):
    def setUp(self):
        dsn = os.environ['REPORT_AI_MEMORY_TEST_DSN']
        if 'dbname=test_' not in dsn:
            raise RuntimeError('Requires disposable test database')
        conn = psycopg2.connect(dsn, cursor_factory=RealDictCursor)
        self.addCleanup(conn.close)
        self.cur = cur = conn.cursor()
        schema = 'profiles_' + uuid.uuid4().hex
        cur.execute(f'CREATE SCHEMA {schema}; SET LOCAL search_path={schema}')
        cur.execute("""
            CREATE TABLE users(id int PRIMARY KEY);
            INSERT INTO users VALUES(1);
            CREATE TABLE inspection_tables(id int PRIMARY KEY, table_name text, is_active bool, active_version_id int);
            CREATE TABLE inspection_checklist_versions(id int PRIMARY KEY, inspection_table_id int,
                version_number int, version_name text, fields jsonb);
            CREATE TABLE stations(id int PRIMARY KEY);
            INSERT INTO stations VALUES (1),(2);
            CREATE TABLE issues(inspection_id int, station_id int, inspection_table_id int,
                checklist_version_id int, standard_id int, created_at date, audit_status text);
            CREATE TABLE inspections(id int, inspection_date date, inspector_completion_status text, checklist_version_id int);
            INSERT INTO inspections VALUES (1,'2026-10-01','已确认完成',NULL),(2,'2026-10-02','待确认',NULL);
            CREATE TABLE checklist_standard_registry(standard_id int, inspection_table_id int,checklist_version_id int);
            INSERT INTO checklist_standard_registry VALUES (11039,2,22);
            INSERT INTO inspection_tables VALUES
                (1,'现场检查明细表（视频）',true,11),(2,'现场检查明细表（现场）',true,23),
                (3,'非油合规性检查（团购）',false,31),(4,'非油检查表（现场）',true,41),
                (5,'计量稽查检查表（现场）',true,51),(6,'计量稽查检查表（视频）',true,61),
                (7,'财务检查表（现场）',true,71),(8,'设备设施检查表（现场）',true,81),
                (9,'质量安全环保检查表（现场）',true,91),(10,'质量安全环保检查表（视频）',true,101);
            INSERT INTO inspection_checklist_versions
                SELECT id*10+n,id,n,'初始版本','[{"field_label":"项目"}]'::jsonb
                FROM inspection_tables CROSS JOIN generate_series(1,4) n;
        """)
        self.migrate('20261101_004_service_report')
        cur.execute("""INSERT INTO inspection_report_service_settings(id,settings,revision)
                       VALUES (1,'{"station_ids":[1]}',3)""")
        self.migrate('20261229_004_report_profiles')

    def migrate(self, name):
        module = importlib.import_module('migrations.versions.' + name)
        with patch.object(module, 'op', SimpleNamespace(execute=self.cur.execute)):
            module.upgrade()

    def resolve(self, kind='on_site_service'):
        return app.resolve_report_profiles(self.cur, kind, '2026-10-01', '2026-11-01')

    def test_all_six_and_settings_isolation(self):
        for kind in app.INSPECTION_REPORT_TYPE_CONFIGS:
            result = self.resolve(kind)
            configured = {p['config_key'] for p in result['profiles'] if p['config_key']}
            self.assertEqual(configured, {kind+'-v1'})
            self.assertEqual(result['matched_key'], result['active_key'])
            self.assertEqual(bool(result['reason']), kind == 'on_site_service')
        old, new = 'on_site_service-v1', 'on_site_service-v3'
        self.assertEqual(load_settings(self.cur, old)['settings']['station_ids'], [1])
        save_settings(self.cur, {'station_ids':[2]}, 3, {'id':1}, old)
        self.migrate('20261229_004_report_profiles')
        self.assertEqual(load_settings(self.cur, old)['settings']['station_ids'], [2])
        self.assertEqual(load_settings(self.cur, new)['settings']['station_ids'], [1])
        with self.assertRaises(ValueError):
            save_settings(self.cur, {}, 3, {'id':1}, old)

    def test_history_before_active_and_mixed_block_even_with_manual_selection(self):
        self.cur.execute("""INSERT INTO issues VALUES
            (1,1,1,11,10000,'2026-11-02','approved'),(1,1,2,NULL,11039,'2026-11-02','approved'),
            (1,1,2,23,11053,'2026-10-01','pending')""")
        state = self.resolve()
        self.assertFalse(state['matched_key'])
        self.assertIn('V2',state['reason'])
        with self.assertRaisesRegex(ValueError, '尚无适配'):
            report_profiles.select(state, 'on_site_service-v1')
        with self.assertRaisesRegex(ValueError, '尚未配置'):
            report_profiles.select(state, state['detected_key'], preview=True)
        self.cur.execute("UPDATE issues SET audit_status='approved'")
        state = self.resolve()
        self.assertIn('V2、V3', state['reason'])
        self.assertFalse(state['matched_key'])
        self.assertEqual(report_profiles.select(state, 'on_site_service-v1', preview=True)['key'],'on_site_service-v1')
        with self.assertRaisesRegex(ValueError, '横跨'):
            app.queue_or_get_inspection_report_job(self.cur, {'id':1}, 'on_site_service', '2026-10',
                True, {'date_from':'2026-10-01','date_to':'2026-10-31'}, state['active_key'])

    def test_same_fields_do_not_approve_new_edition_and_unknown_data_blocks(self):
        self.cur.execute("UPDATE inspection_tables SET active_version_id=24 WHERE id=2")
        self.assertIn('V4', self.resolve()['reason'])
        self.cur.execute("INSERT INTO issues VALUES(1,1,2,21,10,'2026-10-01','approved')")
        self.assertEqual(self.resolve()['matched_key'], 'on_site_service-v1')
        self.cur.execute("UPDATE inspection_checklist_versions SET fields='[]' WHERE id=21")
        self.assertIn('尚无适配', self.resolve()['reason'])
        self.cur.execute("UPDATE issues SET checklist_version_id=NULL")
        self.assertIn('无法确定', self.resolve()['reason'])

    def test_job_pins_actual_profile_and_rechecks_before_writing(self):
        self.cur.execute("""CREATE TABLE inspection_report_jobs (
            task_id text,report_type text,report_month text,period_start date,period_end_exclusive date,
            scope_key text,requested_by int,requested_by_name text,generation_options jsonb,
            status text,progress int,stage_message text,created_at timestamp,updated_at timestamp);
            INSERT INTO issues VALUES(1,1,2,21,10,'2026-10-01','approved')""")
        with patch.object(app,'get_report_workspace',return_value={'revision':1}), \
             patch.object(app,'get_active_inspection_report_job',return_value=None), \
             patch.object(app,'get_inspection_report_job',return_value={}):
            app.queue_or_get_inspection_report_job(self.cur, {'id':1}, 'on_site_service', '2026-10',
                True, {'date_from':'2026-10-01','date_to':'2026-10-31','config_profile':{'key':'untrusted'}})
        self.cur.execute('SELECT generation_options FROM inspection_report_jobs')
        options = self.cur.fetchone()['generation_options']
        self.assertEqual(options['config_profile']['key'], 'on_site_service-v1')
        self.assertEqual(options['service_settings']['station_ids'], [1])
        self.assertEqual(app.check_report_job_profile(self.cur,'on_site_service','2026-10',options),
                         options['config_profile'])
        self.cur.execute("INSERT INTO issues VALUES(1,1,2,22,11,'2026-10-01','approved')")
        with patch.object(app,'report_snapshot_table_available',return_value=True), self.assertRaisesRegex(ValueError,'横跨'):
            app.save_inspection_report_snapshot(self.cur,'on_site_service','2026-10','test',{},None,options)

    def test_non_oil_created_date_confirmation_and_paused_table(self):
        standalone = self.resolve('non_oil')
        binding = report_profiles.select(standalone)
        self.assertEqual([b['version_id'] for b in binding['bindings']], [41])
        options = {tuple(b['version_id'] for b in p['bindings']):p['config_key'] for p in standalone['profiles']}
        self.assertEqual(options[(41,)], 'non_oil-v1')
        self.assertEqual(options[(31,41)], 'non_oil-v1')
        self.assertEqual(options[(42,)], '')
        self.assertEqual(options[(31,42)], '')
        self.cur.execute("""INSERT INTO issues VALUES
            (1,1,3,31,1,'2026-10-31','approved'),(2,1,4,42,2,'2026-10-01','approved'),
            (1,1,4,42,2,'2026-11-01','approved')""")
        state = self.resolve('non_oil')
        self.assertEqual(state['matched_key'], 'non_oil-v1')
        self.assertFalse(state['tables'][0]['enabled'])
        self.assertEqual(state['tables'][0]['usage'][0]['count'], 1)
        self.cur.execute('UPDATE inspection_tables SET active_version_id=42 WHERE id=4')
        self.assertIn('V2', self.resolve('non_oil')['reason'])

    def test_drafts_follow_real_versions_without_enabling_their_panels(self):
        self.cur.execute('DELETE FROM inspection_checklist_versions WHERE id NOT IN (11,21,22,23,91,92,101)')
        service = self.resolve()
        safety = self.resolve('safety_quality')
        for state, count in ((service,3),(safety,2)):
            self.assertEqual(len(state['profiles']), count)
            self.assertEqual(sum(bool(p['config_key']) for p in state['profiles']), 1)
        self.assertIn('V3',service['reason'])
        self.assertTrue(safety['matched_key'])
        self.cur.execute("INSERT INTO issues VALUES(1,1,9,92,1,'2026-10-01','approved')")
        with self.assertRaisesRegex(ValueError, 'V2'):
            report_profiles.select(self.resolve('safety_quality'),'safety_quality-v1')
        self.cur.execute("INSERT INTO issues VALUES(1,1,2,21,2,'2026-10-01','approved')")
        self.assertEqual(report_profiles.select(self.resolve())['key'], 'on_site_service-v1')
        with self.assertRaisesRegex(ValueError, '不一致'):
            report_profiles.select(self.resolve(), 'on_site_service-v3')

    def test_quality_video_restricted_to_onsite_stations(self):
        self.cur.execute("""INSERT INTO issues VALUES
            (1,1,5,51,1,'2026-10-01','approved'),(1,1,6,61,2,'2026-10-01','approved'),
            (1,2,6,62,3,'2026-10-01','approved')""")
        self.assertTrue(self.resolve('quality_measurement')['matched_key'])
        self.cur.execute("UPDATE issues SET station_id=1")
        self.assertIn('横跨', self.resolve('quality_measurement')['reason'])
