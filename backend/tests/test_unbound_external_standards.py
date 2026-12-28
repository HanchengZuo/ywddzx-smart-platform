import gzip
import json
import os
import unittest
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import app as api


class UnboundStandardsTests(unittest.TestCase):
    def test_catalog_shares_details_and_respects_compression_negotiation(self):
        detail = '原始评分说明' * 500
        external = {i: dict(external_standard_id=i, inspection_table_id=3,
                            inspection_table_name='检查表', is_active=i != 12, version_number=2,
                            checklist_version_id=30, table_active=True, standard_enabled=True,
                            standard_detail_text=detail if i == 11 else '未绑定',
                            original_fields=[{'label': '分值', 'value': 0}]) for i in (11, 12)}
        rows = [dict(id=i, internal_standard_id=f'CS{i}', content='正文', is_active=i == 1)
                for i in (1, 2)]
        for accept, compress in [('gzip', True), ('gzip;q=0', False)]:
            cur = MagicMock()
            cur.fetchall.side_effect = [
                [dict(internal_standard_id=i, external_standard_id=11, external_inspection_table_id=3)
                 for i in (1, 2)],
                [{'external_standard_id': 11}],
                [{'internal_standard_id': 1, 'ids': [9]}],
            ]
            with api.app.test_request_context('/api/inspection-internal-standards',
                                              headers={'Accept-Encoding': accept}), \
                 patch.object(api, 'fetch_external_standard_map', return_value=external) as fetch, \
                 patch.object(api, 'get_internal_standard_tag_groups', return_value=[]):
                response = api.sanitize_json_display_text(api.library_catalog_response(cur, rows, []))
            fetch.assert_called_once()
            self.assertEqual(response.headers.get('Content-Encoding'), 'gzip' if compress else None)
            self.assertIn('Accept-Encoding', response.vary)
            data = json.loads(gzip.decompress(response.data) if compress else response.data)
            self.assertEqual([item['external_ids'] for item in data['items']], [[11], [11]])
            self.assertEqual(data['items'][0]['custom_tag_ids'], [9])
            self.assertFalse(data['items'][1]['is_active'])
            self.assertEqual(len(data['externals']), 2)
            self.assertEqual(data['externals'][0]['standard_detail_text'], detail)
            self.assertEqual(data['externals'][0]['checklist_version_id'], 30)
            self.assertEqual(data['externals'][0]['version_number'], 2)
            self.assertTrue(data['externals'][0]['table_active'])
            self.assertFalse(data['externals'][1]['is_active'])
            self.assertEqual(data['view_mode'], 'internal')
            self.assertTrue(response.cache_control.no_store)
            self.assertEqual(data['unbound_externals'][0]['original_fields'][0]['value'], 0)
            self.assertNotIn('usage_mode', data)

    def test_unbound_is_independent_of_filtered_internal_rows(self):
        cur = MagicMock()
        cur.fetchall.return_value = [{'external_standard_id': 11}, {'external_standard_id': 12}]
        external = {
            key: dict(external_standard_id=key, is_active=key in (11, 13))
            for key in (11, 12, 13, 14)
        }
        # Even an empty internal result must not turn archived or shared links into gaps.
        with patch.object(api, 'fetch_external_standard_map', return_value=external):
            links, extra = api.library_links(cur, [], True)
        self.assertEqual(links, {})
        self.assertEqual([(r['external_standard_id'], r['is_active'])
                          for r in extra['unbound_externals']], [(13, True), (14, False)])

    def test_no_catalog_scan_without_opt_in(self):
        cur = MagicMock()
        with patch.object(api, 'fetch_external_standard_map') as catalog:
            self.assertEqual(api.library_links(cur, [], False), ({}, {}))
            catalog.assert_not_called()
            cur.execute.assert_not_called()

    def test_original_fields_follow_the_record_version_not_the_active_one(self):
        cur = MagicMock()
        cur.fetchone.return_value = {'table_name': 'inspection_tables'}
        cur.fetchall.side_effect = [
            [dict(id=1, table_code='site', table_name='现场检查')],
            [dict(standard_id=20, old_text='原文：甲\n乙', score=0, current_text='新版')],
        ]
        old = dict(checklist_version_id=3, version_number=1, version_name='初始版本',
                   active_version_number=2, table_active=True, standard_enabled=True,
                   is_active=False, fields=[
                       dict(field_key='old_text', field_label='评价条款', is_register_visible=False),
                       dict(field_key='score', field_label='分数'),
                       dict(field_key='note', field_label='备注'),
                   ])
        with patch.object(api.checklist_editions, 'available', return_value=True), \
             patch.object(api.checklist_editions, 'standard_metadata', return_value={20: old}), \
             patch.object(api, 'get_management_checklist_fields',
                          return_value=[dict(field_key='current_text', field_label='内容')]):
            item = api.fetch_external_standard_map(cur, include_original=True)[20]
        self.assertFalse(item['is_active'])
        self.assertEqual(item['active_version_number'], 2)
        self.assertEqual(item['original_fields'], [
            {'label': '评价条款', 'value': '原文：甲\n乙'},
            {'label': '分数', 'value': 0},
            {'label': '备注', 'value': None},
        ])


class LibraryViewModeTests(unittest.TestCase):
    url = '/api/inspection-internal-standards'

    def save(self, db, user_id, payload, allowed=True):
        with api.app.test_request_context(self.url + '/view-mode', method='PUT', json=payload), \
             patch.object(api, 'get_current_request_user', return_value={'id': user_id}), \
             patch.object(api, 'get_db_connection', return_value=db), \
             patch.object(api, 'can_view_inspection_standards', return_value=allowed):
            return api.app.make_response(api.set_standard_library_view_mode())

    def test_only_authorized_viewers_can_save_their_own_mode(self):
        db = MagicMock()
        self.assertEqual(self.save(db, 1, {'view_mode': 'external'}, False).status_code, 403)
        for bad in ({'view_mode': 'global'}, {'view_mode': 'external', 'user_id': 2}, [], {}):
            self.assertEqual(self.save(db, 1, bad).status_code, 400)
        db.cursor.return_value.execute.assert_not_called()
        result = self.save(db, 12, {'view_mode': 'external'})
        self.assertEqual(result.get_json()['view_mode'], 'external')
        self.assertEqual(db.cursor.return_value.execute.call_args.args[1], (12, 'external'))
        db.commit.assert_called_once()

    @unittest.skipUnless(os.getenv('ISSUE_LIFECYCLE_DB_TEST') == '1', 'local database opt-in')
    def test_remember_view_across_requests_without_changing_another_user(self):
        conn = api.get_db_connection()
        self.addCleanup(conn.close)
        db = SimpleNamespace(cursor=conn.cursor, close=lambda: None, commit=lambda: None, rollback=lambda: None)
        cur = conn.cursor()
        schema = 'test_library_' + uuid4().hex
        cur.execute(f'CREATE SCHEMA {schema}; SET LOCAL search_path TO {schema}')
        cur.execute('''
            CREATE TABLE users(id integer PRIMARY KEY);
            INSERT INTO users VALUES (1), (2);
            CREATE TABLE inspection_internal_standards(id int, internal_standard_id text, path_values jsonb,
                field_values jsonb, content text, notes text, is_active boolean, created_at timestamp, updated_at timestamp);
        ''')
        migration = import_module('migrations.versions.20261229_001_standard_library_preferences')
        with patch.object(migration.op, 'execute', side_effect=cur.execute):
            migration.upgrade()

        def read(user_id):
            with api.app.test_request_context(self.url + '?wire=library-v1&include_archived=1&include_unbound=1'), \
                 patch.object(api, 'get_current_request_user', return_value={'id': user_id}), \
                 patch.object(api, 'get_db_connection', return_value=db), \
                 patch.object(api, 'can_view_inspection_standards', return_value=True), \
                 patch.object(api, 'get_internal_standard_fields', return_value=[]), \
                 patch.object(api, 'library_catalog_response', side_effect=lambda *args, **kw: kw):
                return api.get_inspection_internal_standards()['view_mode']

        self.assertEqual(read(1), 'internal')
        self.assertEqual(self.save(db, 1, {'view_mode': 'external'}).status_code, 200)
        self.assertEqual(read(1), 'external')
        self.assertEqual(read(2), 'internal')
        self.save(db, 2, {'view_mode': 'external'})
        self.save(db, 1, {'view_mode': 'internal'})
        self.assertEqual(read(1), 'internal')
        self.assertEqual(read(2), 'external')
        cur.execute('DELETE FROM users WHERE id=2')
        cur.execute('SELECT user_id FROM standard_library_preferences')
        self.assertEqual([row['user_id'] for row in cur.fetchall()], [1])
