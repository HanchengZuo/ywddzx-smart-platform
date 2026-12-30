"""Integration test using a transaction-local schema on a disposable PostgreSQL database."""
import os
import unittest
from datetime import date
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from flask import Flask

import app as api
import checklist_versions as editions
from checklist_version_http import register_checklist_versions
from external_standard_status import require_active_standards
from service_report_data import serialize


@unittest.skipUnless(os.getenv('ISSUE_LIFECYCLE_DB_TEST') == '1', 'local database opt-in')
class ChecklistPauseTests(unittest.TestCase):
    def setUp(self):
        conn = api.get_db_connection()
        self.addCleanup(conn.close)
        self.cur = cur = conn.cursor()
        schema = 'test_pause_' + uuid4().hex
        cur.execute(f'CREATE SCHEMA {schema}; SET LOCAL search_path TO {schema}')
        cur.execute('''
            CREATE TABLE users(id integer primary key,real_name text,username text);
            INSERT INTO users(id) VALUES(1);
            CREATE TABLE inspection_tables(id integer primary key,table_name text,table_code text,
                updated_at timestamp,is_active boolean);
            CREATE TABLE inspection_internal_standards(id integer primary key,is_active boolean,updated_at timestamp);
            CREATE TABLE inspection_internal_standard_links(internal_standard_id integer,external_standard_id bigint);
            CREATE TABLE external_standard_status(standard_id bigint primary key,is_active boolean);
        ''')
        cur.execute((Path(__file__).parents[1] / 'checklist_version_schema.sql').read_text())
        cur.execute('''
            INSERT INTO inspection_tables(id,table_name,is_active,active_version_id) VALUES(1,'测试表',TRUE,1);
            INSERT INTO inspection_checklist_versions(inspection_table_id,version_number,version_name,fields)
                VALUES(1,1,'原版','[{}]'),(1,2,'新版','[{}]');
            INSERT INTO checklist_standard_registry(standard_id,inspection_table_id,checklist_version_id)
                VALUES(101,1,1),(102,1,1),(103,1,2);
            INSERT INTO inspection_internal_standards(id,is_active) VALUES(11,true),(12,true);
            INSERT INTO inspection_internal_standard_links VALUES(11,101),(12,102);
        ''')
        for name in ('20261224_002_archive_internal_standards', '20261228_001_pause_checklists'):
            migration = import_module('migrations.versions.' + name)
            with patch.object(migration.op, 'execute', side_effect=cur.execute):
                migration.upgrade()
        app = Flask(__name__)
        db = SimpleNamespace(cursor=conn.cursor, close=lambda: None, commit=lambda: None, rollback=lambda: None)
        self.allowed = True
        register_checklist_versions(app, db=lambda: db, current_user=lambda: {'id': 1},
            has_permission=lambda c,u,p: self.allowed and p == 'manage_checklists',
            normalize_fields=api.normalize_checklist_field_rows, ensure_columns=api.ensure_checklist_field_columns,
            physical_name=api.get_physical_table_name_by_code,
            upsert_fields=lambda *args: None, save_pdf=None, storage_path=None, file_user=None)
        self.client = app.test_client()
        self.url = '/api/management/checklists/1'

    def status(self, enabled, version=1):
        return self.client.put(self.url + '/status', json={
            'is_active': enabled, 'expected_active_version_id': version}).status_code

    def activate(self):
        return self.client.post(self.url + '/versions/2/activate', json={'expected_active_version_id': 1}).status_code

    def test_field_edit_after_clearing_draft_standards(self):
        cur = self.cur
        cur.execute("""
            CREATE TABLE issues(checklist_version_id integer);
            CREATE TABLE inspections(checklist_version_id integer);
            CREATE TABLE inspection_highlights(checklist_version_id integer);
            UPDATE inspection_tables SET table_code='draft' WHERE id=1;
            UPDATE inspection_checklist_versions SET fields='[{"field_key":"topic","field_label":"项目"}]' WHERE id=2;
            UPDATE checklist_standard_registry SET is_deleted=true WHERE standard_id=103;
        """)
        version = editions.version(cur, 1, 2)
        api.ensure_checklist_field_columns(cur, 'inspection_table_draft', version['fields'])
        cur.execute("""INSERT INTO inspection_table_draft(standard_id,checklist_version_id,topic)
                       VALUES(104,2,'原项目');
                       INSERT INTO external_standard_status VALUES(104,false)""")

        def add_field():
            return self.client.put(self.url + '/versions/2', json={
                'revision': version['revision'], 'fields': version['fields'] + [{'field_label': '评分说明'}]})

        # Disabled standards still own their fields until actually deleted.
        self.assertEqual(add_field().status_code, 400)
        cur.execute('DELETE FROM inspection_table_draft WHERE standard_id=104')
        self.assertEqual(editions.versions(cur, 1)[0]['standard_count'], 0)
        for table in ('issues', 'inspections', 'inspection_highlights'):
            with self.subTest(table=table):
                cur.execute(f'INSERT INTO {table} VALUES(2)')
                self.assertEqual(add_field().status_code, 400)
                cur.execute(f'DELETE FROM {table}')

        response = add_field()
        self.assertEqual(response.status_code, 200, response.json)
        saved = editions.version(cur, 1, 2)
        self.assertEqual([f['field_label'] for f in saved['fields']], ['项目', '评分说明'])
        self.assertEqual(saved['active_version_id'], 1)
        cur.execute('SELECT archived_data FROM checklist_standard_registry WHERE standard_id=104 AND is_deleted')
        self.assertEqual(cur.fetchone()['archived_data']['topic'], '原项目')

    def test_pause_resume_and_permanent_retirement(self):
        self.assertEqual(self.status(False), 200)
        self.assertEqual(self.activate(), 409)
        self.assertFalse(any(v['is_active'] for v in editions.versions(self.cur, 1)))
        with self.assertRaises(ValueError):
            editions.require_active(self.cur, 1)
        with self.assertRaises(ValueError):
            require_active_standards(self.cur, [101])
        self.cur.execute('INSERT INTO external_standard_status VALUES(102,false)')
        self.cur.execute('SELECT id FROM inspection_internal_standards WHERE is_active')
        self.assertEqual([row['id'] for row in self.cur.fetchall()], [11])
        self.assertEqual(self.status(True), 200)
        self.assertEqual(editions.require_active(self.cur, 1), 1)
        require_active_standards(self.cur, [101])
        for code in (102, 103):
            with self.assertRaises(ValueError):
                require_active_standards(self.cur, [code])
        self.assertEqual(self.activate(), 200)
        self.cur.execute('SELECT id FROM inspection_internal_standards WHERE is_active')
        self.assertEqual(self.cur.fetchall(), [])
        self.cur.execute('SELECT action FROM checklist_version_events ORDER BY id')
        self.assertEqual([r['action'] for r in self.cur.fetchall()], ['停用检查表', '启用检查表', '启用版本'])

    def test_report_keeps_approved_history_and_confirmed_visits_after_pause(self):
        cur = self.cur
        cur.execute("""
            ALTER TABLE inspection_tables ADD checklist_mode text DEFAULT 'offline';
            UPDATE inspection_tables SET table_name='现场检查明细表（现场）', table_code='history';
            UPDATE inspection_checklist_versions SET fields = jsonb_build_array(
                jsonb_build_object('field_key','topic','field_label',
                    CASE version_number WHEN 1 THEN '考察类别区域' ELSE '项目' END));
            CREATE TABLE inspection_table_history(standard_id int, checklist_version_id int, topic text);
            INSERT INTO inspection_table_history VALUES (101,1,'原项目'),(103,2,'新版项目');
            CREATE TABLE stations(id int,station_name text,region text);
            INSERT INTO stations VALUES (1,'测试站','测试片区'),(2,'空表站','测试片区');
            CREATE TABLE inspections(id int, station_id int, inspection_table_id int, checklist_version_id int,
                inspection_date date,inspector_completion_status text,station_manager_signed_at timestamp);
            INSERT INTO inspections VALUES (1,1,1,1,'2026-10-05','已确认完成'),(2,2,1,1,'2026-10-06','已确认完成');
            CREATE TABLE issues(id int, inspection_id int,station_id int,inspection_table_id int,
                checklist_version_id int, standard_id int, audit_status text, standard_detail_text text,
                created_at timestamp, description text, photo_path text, status text, audited_at timestamp,
                rectification_at timestamp, review_at timestamp, review_result text);
            INSERT INTO issues VALUES (1,1,1,1,1,101,'approved',NULL),(2,1,1,1,1,101,'pending',NULL);
        """)
        user = {'id':1, 'role':'root'}
        def evidence():
            with patch.object(api, 'checklist_physical_table_exists', return_value=True):
                catalog = api.fetch_service_report_catalog(cur, user)
            rows, visits, _ = api.fetch_service_report_inputs(cur, user, date(2026,10,1), date(2026,11,1))
            return [(r['issue_id'], r['category']) for r in serialize(rows, catalog)], len(visits)
        self.assertEqual(evidence(), ([(1,'原项目')], 2))
        cur.execute('INSERT INTO external_standard_status VALUES(101,false)')
        self.assertEqual(evidence(), ([(1,'原项目')], 2))
        self.assertEqual(self.activate(), 200)
        self.assertEqual(self.status(False, version=2), 200)
        self.assertEqual(evidence(), ([(1,'原项目')], 2))
        with self.assertRaises(ValueError):
            require_active_standards(cur, [101])

    def test_permission_and_stale_requests(self):
        self.allowed = False
        self.assertEqual(self.status(False), 403)
        self.allowed = True
        self.assertEqual(self.status('false'), 400)
        self.assertEqual(self.status(False, 2), 409)
        self.assertEqual(self.status(True), 409)
        self.assertTrue(editions.version(self.cur, 1)['is_active'])
