import unittest
from io import BytesIO
from unittest.mock import Mock

from openpyxl import load_workbook

import app
import highlights


class HighlightExportTests(unittest.TestCase):
    def test_only_selected_columns_and_literal_text(self):
        options = highlights.export_options({'include_fields': {
            'display_id': True, 'description': True, 'status_label': True, 'review_note': True}})
        self.assertNotIn('review_note', options['include_fields'])
        self.assertFalse(options['include_photos']['issue_photo'])
        output = BytesIO()
        rows = [dict(id=4, display_id='HL4', inspection_table_name='现场', description='=1+1',
                     status_label='待审核', inspector_phone='private')]
        app.write_issue_export_xlsx(output, rows, options)
        sheet = load_workbook(output).active
        self.assertEqual(list(sheet.values), [('亮点ID', '亮点描述', '亮点状态'), ('HL4', '=1+1', '待审核')])
        self.assertEqual(sheet['B2'].data_type, 's')

    def test_download_rechecks_contacts_and_highlight_scope(self):
        core, cur = Mock(), Mock()
        core.has_permission.return_value = True
        core.should_hide_inspector_contact_info.return_value = True
        core.build_issue_list_visibility_scope.return_value = ([], [])
        options = highlights.export_options({'include_fields': {'inspector_phone': True, 'display_id': True}})
        with self.assertRaises(PermissionError):
            highlights.export_rows(core, cur, {}, options, ids=[4], check_only=True)
        options['include_fields']['inspector_phone'] = False
        cur.fetchall.return_value = []
        with self.assertRaises(PermissionError):
            highlights.export_rows(core, cur, {}, options, ids=[4], check_only=True)
        self.assertIn('FROM inspection_highlights', cur.execute.call_args.args[0])
