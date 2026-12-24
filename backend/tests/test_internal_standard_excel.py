from io import BytesIO
import unittest
from unittest.mock import patch, MagicMock

from openpyxl import load_workbook

import app as api
import internal_standard_excel as excel


GROUPS = [dict(group_name='环节', tags=[dict(id=1, tag_name='设备'), dict(id=2, tag_name='现场')])]
ITEMS = [dict(id=1, internal_standard_id='A1', content='=文本', is_active=True,
              updated_at='2026-12-24', custom_tags=[dict(group_name='环节', tag_name='设备')],
              linked_externals=[dict(external_standard_id=12, inspection_table_name='检查表')])]
EXTERNAL = {12: {'inspection_table_id': 1}, 13: {'inspection_table_id': 1}}


def edited(rows):
    book = load_workbook(excel.workbook([], GROUPS, editable=True))
    for row in rows:
        book.active.append(row)
    out = BytesIO()
    book.save(out)
    return out.getvalue()


class ExchangeTests(unittest.TestCase):
    def test_archive_is_read_only_even_when_external_disappears(self):
        items = [dict(ITEMS[0], content='历史内容', is_active=False)]
        original = excel.workbook(items, GROUPS, editable=True).getvalue()
        preview, writes = excel.plan_import(original, items, GROUPS, {})
        self.assertEqual(preview['counts']['unchanged'], 1)
        self.assertFalse(writes)
        for row in (['A1', '历史内容', '12', '启用', '设备'],
                    ['A1', '改动', '13', '停用', '现场']):
            preview, writes = excel.plan_import(edited([row]), items, GROUPS, EXTERNAL)
            self.assertIn('已封存', preview['errors'][0]['message'])
            self.assertFalse(writes)

    def test_no_new_binding_to_inactive_version(self):
        for flag in ('standard_enabled', 'is_active'):
            data = edited([['', '新内容', '12、13', '启用']])
            preview, writes = excel.plan_import(data, ITEMS, GROUPS, {12: {}, 13: {flag: False}})
            self.assertIn('停用', preview['errors'][0]['message'])
            self.assertFalse(writes)

    def test_full_grid_including_empty_tags_and_instructions(self):
        items = [*ITEMS, dict(ITEMS[0], internal_standard_id='A2', custom_tags=[], is_active=False)]
        for editable in (True, False):
            book = load_workbook(excel.workbook(items, GROUPS, editable=editable))
            self.assertIsNone(book.active['E3'].value)
            for sheet in book:
                for row in sheet:
                    for cell in row:
                        for edge in ('left', 'right', 'top', 'bottom'):
                            self.assertEqual(getattr(cell.border, edge).style, 'thin',
                                             f'{sheet.title} {cell.coordinate} {edge}')

    def test_unchanged_round_trip_and_formula_text(self):
        data = excel.workbook(ITEMS, GROUPS, editable=True).getvalue()
        self.assertEqual(load_workbook(BytesIO(data)).active['B2'].data_type, 's')
        summary, writes = excel.plan_import(data, ITEMS, GROUPS, EXTERNAL)
        self.assertEqual(summary['counts']['unchanged'], 1)
        self.assertEqual(writes, [])
        public = excel.workbook(ITEMS, GROUPS, editable=False)
        self.assertIn('检查表', load_workbook(public).active['F2'].value)
        with self.assertRaises(ValueError):
            excel.plan_import(public.getvalue(), ITEMS, GROUPS, EXTERNAL)

    def test_update_append_and_preview_binding(self):
        data = edited([['a1', '新内容', '13、12', '停用', '现场\n设备'], ['', '另一条', 12]])
        preview, writes = excel.plan_import(data, ITEMS, GROUPS, EXTERNAL)
        self.assertEqual(preview['counts'], dict(created=1, updated=1, unchanged=0, errors=0))
        self.assertEqual(preview['changes'][0]['fields'][0]['before'], '=文本')
        self.assertEqual(writes[0]['external_ids'], [12, 13])
        self.assertEqual(writes[0]['tag_ids'], [2, 1])
        self.assertFalse(writes[0]['active'])
        self.assertTrue(writes[1]['active'])
        args = ('secret', 7, data, ITEMS, GROUPS, writes)
        token = excel.verify_preview(*args)
        excel.verify_preview(*args, token)
        for actor, payload, state in [(8, data, ITEMS), (7, b'changed', ITEMS), (7, data, [])]:
            with self.assertRaises(ValueError):
                excel.verify_preview('secret', actor, payload, state, GROUPS, writes, token)

    def test_all_errors_prevent_confirmation_and_changed_headers_fail(self):
        data = edited([['A1', '保留', 12, '启用'], ['A1', '重复', 13, '停用'], ['', '缺少外部'],
                       ['', '重复绑定', '12,12'], ['', '错误外部', 77], ['', '标签', 12, '启用', '未知'],
                       ['未知ID', '内容', 12], ['', '=1+1', 12], ['', '状态', 12, '未知']])
        result, _ = excel.plan_import(data, ITEMS, GROUPS, EXTERNAL)
        self.assertEqual([row['row'] for row in result['errors']], list(range(3, 11)))
        with self.assertRaisesRegex(ValueError, '表头'):
            excel.plan_import(data, ITEMS, [], EXTERNAL)
        with patch.object(api, 'get_db_connection', return_value=MagicMock()), \
                patch.object(api, 'require_management_user', return_value={'id': 7}), \
                patch.object(api, 'fetch_external_standard_map', return_value=EXTERNAL), \
                patch.object(api, 'internal_excel_state', return_value=(ITEMS, GROUPS)), \
                patch.object(api, 'apply_internal_excel') as write:
            for action in ('preview', 'confirm'):
                with api.app.test_request_context(method='POST', data={'file': (BytesIO(data), 'data.xlsx'), 'token': 'x'}):
                    response = api.app.make_response(api.import_internal_excel(action))
                    self.assertNotIn('token', response.json)
                    self.assertEqual(response.status_code, 200 if action == 'preview' else 400)
            write.assert_not_called()

    def test_switch_requires_separate_permission(self):
        key = 'switch_inspection_standard_source'
        self.assertTrue(api.role_default_permission('root', key))
        for role in api.ROLE_OPTIONS:
            if role != 'root':
                self.assertFalse(api.role_default_permission(role, key))
        with api.app.test_request_context(method='PUT', json={'mode': 'external'}), \
                patch.object(api, 'get_db_connection', return_value=MagicMock()), \
                patch.object(api, 'require_management_user', return_value={'id': 2, 'role': 'supervisor'}), \
                patch.object(api, 'get_effective_permissions', return_value={'manage_internal_standards': True}) as grants, \
                patch.object(api, 'save_inspection_standard_usage_mode', return_value={'mode_label': '外部规范库'}) as save:
            self.assertEqual(api.update_management_internal_standard_usage_mode()[1], 403)
            save.assert_not_called()
            grants.return_value[key] = True
            self.assertEqual(api.update_management_internal_standard_usage_mode().status_code, 200)
            save.assert_called_once()

    def test_multiple_internal_selections_keep_one_issue_and_all_references(self):
        internal = [{'internal_standard_id': 'A1', 'content': '甲'}, {'internal_standard_id': 'B1', 'content': '乙'}]
        rows = [(row, [], [{'external_standard_id': 12}]) for row in internal]
        with patch.object(api, 'fetch_internal_standard_by_code', side_effect=rows), \
                patch.object(api, 'fetch_external_standard_map', return_value={12: {'standard_detail_text': '内容'}}), \
                patch.object(api, 'fetch_internal_links_by_external_ids', return_value={12: internal}), \
                patch.object(api, 'require_active_standards'):
            for mode, selected in [('internal', internal), ('external', [{'standard_id': 12}])]:
                result = api.resolve_registration_standards(None, selected, mode)
                self.assertEqual(len(result), 1)
                self.assertEqual(result[0]['internal_standard_id'], 'A1、B1')
                self.assertEqual(result[0]['internal_standard_detail_text'], '【A1】甲\n【B1】乙')
        backup = api.normalize_internal_standards_backup_payload({
            'backup_type': 'ywddzx_internal_standards', 'fields': [],
            'standards': [dict(row, external_links=[12, 13]) for row in internal]})
        self.assertEqual(len(backup['standards']), 2)
