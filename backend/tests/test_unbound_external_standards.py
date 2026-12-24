import unittest
from unittest.mock import MagicMock, patch

import app as api


class UnboundStandardsTests(unittest.TestCase):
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
