import gzip
import json
import unittest
from unittest.mock import MagicMock, patch

import app as api


class UnboundStandardsTests(unittest.TestCase):
    def test_catalog_shares_details_and_respects_compression_negotiation(self):
        detail = '原始评分说明' * 500
        external = {i: dict(external_standard_id=i, inspection_table_id=3,
                            inspection_table_name='检查表', is_active=i != 12,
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
