from datetime import date
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import MagicMock, patch

from openpyxl import load_workbook
from PIL import Image

import app as api
import non_oil_excel


class NonOilExcelTests(TestCase):
    def setUp(self):
        self.db = MagicMock()
        self.user = {'id': 19}
        self.mock('get_db_connection', self.db)
        self.mock('non_oil_key_settings', api.key_rules.defaults())
        self.auth = self.mock('get_authorized_inspection_report_user', self.user)
        self.context = api.app.test_request_context('/api/inspection-reports/non-oil-issues.xlsx?'
                                                    'month=2026-12&date_from=2026-11-01&date_to=2026-11-30')
        self.context.push()
        self.addCleanup(self.context.pop)

    def mock(self, name, value):
        p = patch.object(api, name, return_value=value)
        self.addCleanup(p.stop)
        return p.start()

    def test_download_uses_saved_selection_effective_categories_and_photos(self):
        with TemporaryDirectory() as folder:
            photo = Path(folder) / 'photo.jpg'
            Image.new('RGB', (420, 640), 'blue').save(photo)
            self.mock('resolve_storage_abs_path', str(photo))
            base = {'station_name': '测试站', 'region': '南汇片区', 'table_name': api.NON_OIL_REPORT_ONSITE_TABLE,
                    'standard_detail_text': '检查项目：其他\n检查内容：检查价签', 'description': '=1+1'}
            fetch = self.mock('fetch_non_oil_report_issue_rows', [
                dict(base, id=93, issue_photo='photo.jpg'),
                dict(base, id=11), dict(base, id=12, standard_id=5040), dict(base, id=14, description='排除词'),
                dict(base, id=82, standard_detail_text='检查项目：销售行为\n检查内容：其他'),
                dict(base, id=95, table_name=api.NON_OIL_REPORT_GROUP_PURCHASE_TABLE,
                     standard_detail_text='稽核项目：团购业务\n稽核内容：审批单'),
            ])
            self.mock('get_non_oil_report_excluded_issue_ids', {11})
            self.mock('read_non_oil_rules', {'ids': ['5040'], 'keywords': ['排除词']})
            self.mock('non_oil_library_internal_codes', {})
            self.mock('get_non_oil_report_classification_map', {
                93: {'ai_category': '特殊扣分项', 'effective_category': '仓库管理情况', 'classification_source': 'manual'}})
            key_lookup = self.mock('get_non_oil_key_issue_classification_map', {
                93: {'ai_category': '月度盘点', 'effective_category': '重点商品', 'classification_source': 'manual'},
                82: {'effective_category': api.NON_OIL_KEY_ISSUE_EXCLUDED, 'classification_source': 'ai'}})
            response = api.export_non_oil_issues()
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.cache_control.no_store)
            response.direct_passthrough = False
            data = response.get_data()
            self.assertEqual(len(data), response.content_length)
            response.close()
            fetch.assert_called_once_with(self.db.cursor(), self.user, date(2026, 11, 1),
                                          date(2026, 12, 1), {}, apply_station_filter=False)
            key_lookup.assert_called_once_with(self.db.cursor(), [93, 82, 95])
            self.auth.assert_called_once_with(self.db.cursor(), report_type=api.REPORT_SNAPSHOT_TYPE_NON_OIL)

        sheet = load_workbook(BytesIO(data)).active
        self.assertEqual(sheet['A1'].value, '2026年11月非油检查问题清单')
        self.assertEqual(sheet['A1'].font.sz, 16)
        self.assertEqual(sheet['A1'].fill.fgColor.rgb, 'FF8CDDFA')
        self.assertEqual(sheet['C2'].font.name, '宋体')
        self.assertEqual(sheet['C2'].fill.fgColor.rgb, 'FFDCEBFF')
        self.assertEqual(sheet.freeze_panes, 'A3')
        self.assertEqual(sheet.auto_filter.ref, 'A2:J5')
        self.assertEqual(tuple(c.value for c in sheet[2]), non_oil_excel.HEADERS)
        self.assertEqual([c.value for c in sheet[3][:9]], [93, 1, '南汇片区', '测试站', '仓库管理情况',
                                                          '检查价签', '是', '重点商品', '=1+1'])
        self.assertEqual(sheet['I3'].data_type, 's')
        self.assertEqual([c.value for c in sheet[4][4:8]], ['销售行为', '其他', '否', None])
        self.assertEqual([c.value for c in sheet[5][4:8]], ['团购业务', '审批单', '待分类', None])
        self.assertEqual(sheet['J4'].value, '无照片')
        self.assertEqual(len(sheet._images), 1)
        anchor = sheet._images[0].anchor._from
        self.assertEqual((anchor.row, anchor.col), (2, 9))
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                for edge in ['top', 'bottom', 'left', 'right']:
                    self.assertEqual(getattr(cell.border, edge).style, 'thin', cell.coordinate)

    def test_access_and_empty_selection(self):
        items = self.mock('non_oil_excel_items', [])
        self.auth.side_effect = PermissionError('无权访问')
        self.assertEqual(api.export_non_oil_issues()[1], 403)
        items.assert_not_called()
        self.auth.side_effect = None
        self.assertEqual(api.export_non_oil_issues()[1], 400)

    def test_custom_range_and_all_key_categories(self):
        self.assertEqual(non_oil_excel.list_title(date(2026, 11, 28), date(2026, 12, 3)),
                         '2026-11-28至2026-12-02非油检查问题清单')
        keys = {i: {'effective_category': cat, 'classification_source': 'ai'}
                for i, cat in enumerate(api.NON_OIL_KEY_ISSUE_CATEGORIES, 1)}
        self.mock('selected_non_oil_classification_data', ([{'id': i} for i in keys], {}, keys))
        rows = api.non_oil_excel_items(self.db.cursor(), self.user, None, None)
        self.assertEqual([r['key_category'] for r in rows], api.NON_OIL_KEY_ISSUE_CATEGORIES)
        self.assertTrue(all(r['key_flag'] == '是' for r in rows))
