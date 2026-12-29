import importlib
import os
import tempfile
import unittest
import uuid
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

import psycopg2
from flask import Flask
from openpyxl import load_workbook
from PIL import Image
from psycopg2.extras import RealDictCursor

import app
import reclassify_store_panoramas as move
import store_panoramas as photos
from area_roles import specialist_api_allowed


class PermissionTests(unittest.TestCase):
    def test_defaults_and_revocation(self):
        item = next(p for p in app.PERMISSION_CATALOG if p['key'] == photos.PERMISSION)
        self.assertEqual({r for r, allowed in item['defaults'].items() if allowed}, {
            'root', 'supervisor_manager', 'supervisor', 'non_oil', 'station_manager', 'area_account', 'area_non_oil'})
        for enabled in (False, True):
            effective = app.enforce_exclusive_permissions({photos.PERMISSION: enabled}, 'area_non_oil')
            self.assertEqual(effective[photos.PERMISSION], enabled)
        self.assertTrue(specialist_api_allowed('store_panoramas', '/api/store-panoramas', 'GET'))
        self.assertFalse(specialist_api_allowed('store_panoramas', '/api/store-panoramas', 'POST'))


@unittest.skipUnless(os.getenv('REPORT_AI_MEMORY_TEST_DSN'), 'requires isolated PostgreSQL')
class PanoramaTests(unittest.TestCase):
    def setUp(self):
        dsn = os.environ['REPORT_AI_MEMORY_TEST_DSN']
        if 'dbname=test_' not in dsn:
            raise RuntimeError('Requires test database')
        conn = psycopg2.connect(dsn, cursor_factory=RealDictCursor)
        self.addCleanup(conn.close)
        cur = self.cur = conn.cursor()
        schema = 'photos_' + uuid.uuid4().hex
        cur.execute(f'CREATE SCHEMA {schema}; SET LOCAL search_path={schema}')
        cur.execute("""
            CREATE TABLE users(id int PRIMARY KEY, username text, real_name text, phone text);
            CREATE TABLE stations(id int PRIMARY KEY, station_name text, region text,
                station_manager_name text, station_manager_phone text);
            INSERT INTO users VALUES(7,'name','检查员','01234');
            INSERT INTO stations VALUES (1,'站一','甲','站长','001'), (2,'站二','乙','经理','002');
        """)
        migration = importlib.import_module('migrations.versions.20261229_005_store_panoramas')
        with patch.object(migration, 'op', SimpleNamespace(execute=cur.execute)):
            migration.upgrade()
            migration.upgrade()
        self.user = {'id':7, 'role':'supervisor'}
        self.core = core = Mock()
        core.get_current_request_user.return_value = self.user
        core.get_db_connection.return_value.cursor.return_value = cur
        core.has_permission.return_value = True
        core.should_hide_inspector_contact_info.return_value = False
        core.get_user_station_region_scope_overrides.return_value = ['甲']
        core.normalize_page_args = app.normalize_page_args
        core.save_uploaded_file.return_value = '/issues/new.jpg'
        server = Flask(__name__)
        photos.register(server, core)
        self.client = server.test_client()
        self.options = photos.export_options({'include_fields': {k: True for _, k in photos.EXPORT_COLUMNS}})

    def seed(self):
        self.cur.execute("""INSERT INTO inspection_store_panoramas
            (station_id,inspector_id,photo_path,description,created_at) VALUES
            (1,7,'/issues/a.jpg','门店全景','2026-10-10'), (2,7,'/issues/b.jpg','店内','2026-11-11')""")

    def test_registration_without_table_or_audit(self):
        url = '/api/store-panoramas'
        self.assertEqual(self.client.post(url, data={'station_id':1}).status_code, 400)
        result = self.client.post(url, data={'station_id':1, 'inspector_id':99, 'photo':(BytesIO(b'abc'), 'a.jpg')})
        self.assertEqual(result.json['id'], 'QJ1')
        row = self.client.get(url).json['items'][0]
        self.assertEqual(row['description'], '便利店全景')
        self.assertEqual(row['inspector'], '检查员')
        self.assertNotIn('audit_status', row)
        self.assertNotIn('inspection_table_id', row)
        self.core.has_permission.return_value = False
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url).status_code, 403)

    def test_scope_on_options_list_photo_export_and_download(self):
        self.seed()
        url = '/api/store-panoramas'
        self.assertEqual(self.client.get(url + '?month=2026-10&id=qj1').json['total'], 1)
        self.assertEqual(self.client.get(url + '?month=2026-11&id=QJ1').json['total'], 0)
        for role in ['station_manager', 'area_account', 'area_non_oil']:
            self.user.update(role=role, station_id=1)
            self.assertEqual(self.client.get(url + '/filter-options').json['stations'], ['站一'])
            self.assertEqual(self.client.get(url + '?id=QJ2').json['total'], 0)
            self.assertTrue(photos.media_access(self.core, self.cur, self.user, 'issues/a.jpg'))
            self.assertFalse(photos.media_access(self.core, self.cur, self.user, 'issues/b.jpg'))
            self.assertIsNone(photos.media_access(self.core, self.cur, self.user, 'issues/other.jpg'))
            rows = photos.export_rows(self.core, self.cur, self.user, self.options)
            self.assertEqual([r['display_id'] for r in rows], ['QJ1'])
            with self.assertRaises(PermissionError):
                photos.export_rows(self.core, self.cur, self.user, self.options, ids=[1, 2], check_only=True)
        self.core.should_hide_inspector_contact_info.return_value = True
        self.assertNotIn('inspector_phone', self.client.get(url).json['items'][0])
        self.assertEqual(self.client.get(url + '/filter-options').json['inspectors'], [])
        with self.assertRaises(PermissionError):
            photos.export_rows(self.core, self.cur, self.user, self.options)
        for regions in ([], ['甲', '乙']):
            self.core.get_user_station_region_scope_overrides.return_value = regions
            self.assertEqual(self.client.get(url).json['total'], 0)

    def test_photo_workbook(self):
        self.seed()
        rows = photos.export_rows(self.core, self.cur, self.user, self.options, query={'station':['站一']})
        output = BytesIO()
        with tempfile.NamedTemporaryFile(suffix='.jpg') as image:
            Image.new('RGB', (20, 20)).save(image.name)
            with patch.object(app, 'get_issue_export_embedded_image_path', return_value=image.name):
                app.write_issue_export_xlsx(output, rows, self.options)
        sheet = load_workbook(output).active
        self.assertEqual(list(next(sheet.values)), [label for label, _ in photos.EXPORT_COLUMNS])
        self.assertEqual(sheet['A2'].value, 'QJ1')
        self.assertEqual(len(sheet._images), 1)

    def test_reclassification_archives_without_losing_siblings_and_is_idempotent(self):
        cur = self.cur
        cur.execute("""
            CREATE TABLE inspections(id int PRIMARY KEY, signature text);
            INSERT INTO inspections VALUES(1012,'signed');
            CREATE TABLE issues(id int PRIMARY KEY, inspection_id int, station_id int DEFAULT 1,
                inspector_id int DEFAULT 7, description text DEFAULT '原始描述',
                photo_path text DEFAULT '/issues/original.jpg', created_at timestamp DEFAULT '2026-06-01');
            INSERT INTO issues(id,inspection_id) SELECT n,1012 FROM generate_series(3314,3322) n;
            CREATE TABLE inspection_highlights AS SELECT * FROM issues WHERE id=3315;
            CREATE TABLE events(issue_id int REFERENCES issues(id) ON DELETE CASCADE, note text);
            INSERT INTO events VALUES(3314,'待复核');
            SELECT to_jsonb(i) AS data FROM issues i WHERE id IN (3315,3314) ORDER BY id DESC;
        """)
        expected = move.digest([row['data'] for row in cur.fetchall()])
        sources = [('highlight','inspection_highlights',[3315]), ('issue','issues',[3314])]
        with patch.multiple(move, SOURCES=sources, HIGHLIGHTS=[3315], SOURCE_DIGEST=expected, EXPECTED_HISTORY={'events':1}):
            with self.assertRaises(RuntimeError):
                move.reclassify(cur, lambda _: None, True)
            self.assertFalse(move.reclassify(cur, lambda _: __file__)['applied'])
            self.assertTrue(move.reclassify(cur, lambda _: __file__, True)['applied'])
            self.assertEqual(move.reclassify(cur, lambda _: __file__, True), {'already_moved':2})
        cur.execute("SELECT related FROM inspection_store_panorama_sources WHERE source_kind='issue'")
        self.assertEqual(cur.fetchone()['related']['events'][0]['note'], '待复核')
        cur.execute('SELECT count(*) AS n FROM issues')
        self.assertEqual(cur.fetchone()['n'], 8)
