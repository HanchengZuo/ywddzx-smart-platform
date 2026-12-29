from io import BytesIO
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from openpyxl import load_workbook

import checklist_standard_excel as excel


VERSION = {
    'inspection_table_id': 13, 'id': 2, 'table_name': '质量检查', 'version_number': 2,
    'version_name': '修订草稿', 'fields': [
        {'field_key': 'topic', 'field_label': '检查主题', 'is_register_visible': True},
        {'field_key': 'notes', 'field_label': '评分说明', 'is_register_visible': False},
    ],
}


def fill(template, cells):
    book = load_workbook(BytesIO(template))
    for key, value in cells.items():
        book.active[key] = value
    output = BytesIO()
    book.save(output)
    return output.getvalue()


class ExportTest(unittest.TestCase):
    def test_separate_sheets_keep_version_columns_and_literal_values(self):
        name = "检查表/名称:[]?" * 5
        a = dict(VERSION, table_name=name, is_active=True,
                 rows=[dict(standard_id=100, topic='=1+1', notes='换行\n' + '长文本' * 20)])
        b = dict(a, version_number=1, is_active=False, fields=[VERSION['fields'][0]],
                 rows=[dict(standard_id=99, topic='001')])
        book = load_workbook(excel.make_export([a, b, dict(b, table_name=name + '乙')], str))
        self.assertEqual(len(book.worksheets), 3)
        self.assertTrue(all(len(s.title) <= 31 and '/' not in s.title for s in book))
        current, old, duplicate = book.worksheets
        self.assertTrue(current.title.endswith('v2'))
        self.assertNotEqual(old.title, duplicate.title)
        self.assertIn('当前启用', current['A2'].value)
        self.assertIn('未启用', old['A2'].value)
        self.assertEqual([c.value for c in current[3]], ['外部规范ID', '检查主题', '评分说明'])
        self.assertEqual([c.value for c in old[4]], [99, '001'])
        self.assertEqual((current['B4'].value, current['B4'].data_type), ('=1+1', 's'))
        self.assertEqual(current.freeze_panes, 'B4')
        self.assertEqual(current.auto_filter.ref, 'A3:C4')
        self.assertEqual(current['C4'].border.right.style, 'thin')
        self.assertGreater(current.row_dimensions[4].height, old.row_dimensions[4].height)

    def test_reject_invalid_selection_and_unauthorized_user(self):
        import app as api
        for ids in (None, '1', [], [False], [0], [1.2], [None], [2**35]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                api.checklist_export_versions(None, ids)
        with api.app.test_request_context('/api/inspection-table-originals/external-standards/export',
                                          method='POST', json={'version_ids': [1]}), \
                patch.object(api, 'get_current_request_user', return_value={'id': 17}), \
                patch.object(api, 'get_db_connection'), patch.object(api, 'can_view_checklist_originals', return_value=False):
            self.assertEqual(api.export_inspection_table_external_standards()[1], 403)

    @unittest.skipUnless(os.getenv('CHECKLIST_EXPORT_DB_TEST') == '1', 'isolated PostgreSQL temporary tables')
    def test_batch_endpoint_keeps_physical_data_in_its_own_version(self):
        import app as api
        from psycopg2.extras import Json
        conn = api.get_db_connection()
        self.addCleanup(conn.close)
        cur = conn.cursor()
        cur.execute("""
            CREATE TEMP TABLE inspection_tables(id int, table_name text, table_code text, is_active bool, active_version_id int);
            CREATE TEMP TABLE inspection_checklist_versions(id int, inspection_table_id int, version_number int, version_name text, fields jsonb);
            CREATE TEMP TABLE checklist_standard_registry(standard_id int, inspection_table_id int, checklist_version_id int, is_deleted bool);
            CREATE TEMP TABLE inspection_table_qa_test(standard_id int, topic text, notes text);
            CREATE TEMP TABLE inspection_table_qa_other(standard_id int, notes text);
            INSERT INTO inspection_tables VALUES (1,'甲表','qa_test',true,2),(2,'乙表','qa_other',true,3);
            INSERT INTO inspection_checklist_versions VALUES
                (1,1,1,'旧版',%s),(2,1,2,'新版',%s),(3,2,1,'初版',%s),(4,2,2,'空版',%s);
            INSERT INTO checklist_standard_registry VALUES (99,1,1,false),(100,1,2,false),(101,1,2,true),(102,2,3,false);
            INSERT INTO inspection_table_qa_test VALUES (99,'原内容','无关'),(100,'新规范','说明'),(101,'已删','已删');
            INSERT INTO inspection_table_qa_other VALUES (102,'另一张');
        """, (Json(VERSION['fields'][:1]), Json(VERSION['fields']), Json(VERSION['fields'][1:]), Json([])))
        with patch.object(api, 'checklist_physical_table_exists', return_value=True):
            for ids in ([1, 4], [1, 888]):
                with self.assertRaises(ValueError):
                    api.checklist_export_versions(cur, ids)
            with api.app.test_request_context('/api/inspection-table-originals/external-standards/export',
                                              method='POST', json={'version_ids': [1, 1, 2, 3]}), \
                    patch.object(api, 'get_current_request_user', return_value={'id': 17}), \
                    patch.object(api, 'get_db_connection', return_value=conn), \
                    patch.object(api, 'can_view_checklist_originals', return_value=True):
                response = api.export_inspection_table_external_standards()
        self.assertEqual(response.headers['X-External-Standard-Count'], '3')
        response.direct_passthrough = False
        book = load_workbook(BytesIO(response.get_data()))
        self.assertEqual(book.sheetnames, ['甲表 v2', '甲表 v1', '乙表 v1'])
        self.assertEqual([[c.value for c in s[4]] for s in book],
                         [[100, '新规范', '说明'], [99, '原内容'], [102, '另一张']])
        self.assertTrue(all(s.max_row == 4 for s in book))


class TemplateTest(unittest.TestCase):
    def setUp(self):
        self.template = excel.make_template(VERSION, 'test').getvalue()

    def test_configured_columns_including_hidden_and_blank_rows(self):
        sheet = load_workbook(BytesIO(self.template)).active
        self.assertEqual([c.value for c in sheet[1]], ['检查主题', '评分说明'])
        self.assertTrue(sheet.protection.sheet and sheet['A1'].protection.locked)
        self.assertFalse(sheet.column_dimensions['A'].protection.locked)
        raw = fill(self.template, {'A2': '001', 'B2': 0, 'B4': ' 多行\n内容 '})
        self.assertEqual(excel.read_template(raw, VERSION, 'test'),
                         [(2, ('001', '0')), (4, ('', '多行\n内容'))])

    def test_template_identity(self):
        with self.assertRaisesRegex(excel.InvalidTemplate, '保存字段'):
            excel.make_template(dict(VERSION, fields=[]), 'test')
        for changes in [dict(inspection_table_id=9), dict(id=3), dict(fields=VERSION['fields'][::-1])]:
            with self.subTest(changes=changes), self.assertRaisesRegex(excel.InvalidTemplate, '不匹配'):
                excel.read_template(self.template, dict(VERSION, **changes), 'test')

    def test_reject_invalid_content(self):
        for changes, error in [
            ({}, '未找到'), ({'A1': '自定义字段'}, '列表头'),
            ({'B1': None}, '列表头'), ({'C1': '外部规范 ID'}, '未配置'),
            ({'C2': '多余数据'}, '之外'), ({'B2': '=1+2'}, '公式'),
            ({'A2': 'x', 'A5': ' x '}, '第 5 行与第 2 行'), ({'B3': 'x' * 3001}, '3000'),
        ]:
            with self.subTest(error=error), self.assertRaisesRegex(excel.InvalidTemplate, error):
                excel.read_template(fill(self.template, changes), VERSION, 'test')
        with self.assertRaises(excel.InvalidTemplate):
            excel.read_template(b'not xlsx', VERSION, 'test')


@unittest.skipUnless(os.getenv('EXCEL_IMPORT_TEST') == '1' and os.getenv('DB_NAME') == 'excel_148_test',
                     'Requires an empty disposable PostgreSQL database excel_148_test')
class ImportIntegrationTest(unittest.TestCase):
    def test_preview_confirm_version_isolation_and_registry(self):
        from flask import Flask, g
        from psycopg2.extras import Json
        import app as api
        import checklist_version_migration

        conn = api.get_db_connection()
        self.addCleanup(conn.close)
        with conn, conn.cursor() as cur:
            cur.execute('''CREATE TABLE users(id integer PRIMARY KEY, real_name text, username text);
                CREATE TABLE issues(standard_id bigint);
                CREATE TABLE inspection_internal_standard_links(external_standard_id bigint);
                CREATE TABLE inspection_auto_audit_rules(external_standard_id bigint);
                CREATE TABLE inspection_auto_audit_logs(external_standard_id bigint);
                CREATE TABLE station_score_adjustments(standard_id bigint);
                CREATE TABLE inspection_report_safety_requirements(external_standard_id text);
                CREATE TABLE external_standard_status(standard_id bigint);
                INSERT INTO users VALUES (17, '管理员', 'test');
                CREATE TABLE inspection_tables(id integer PRIMARY KEY, table_code text, table_name text,
                    checklist_mode text, standard_id_base integer, description text, is_active boolean,
                    created_at timestamp, updated_at timestamp);
                CREATE TABLE inspection_table_qa_test(standard_id bigint UNIQUE, topic text, notes text);''')
            from importlib import import_module
            migration = import_module('migrations.versions.20261229_002_standard_usage')
            with patch.object(migration.op, 'execute', side_effect=cur.execute):
                migration.upgrade()
            cur.execute((Path(__file__).parents[1] / 'checklist_version_schema.sql').read_text())
            cur.execute('''INSERT INTO inspection_tables(id,table_code,table_name,standard_id_base,is_active,active_version_id)
                VALUES(13,'qa_test','质量检查',13000,true,1);
                INSERT INTO inspection_checklist_versions(inspection_table_id,version_number,version_name,fields)
                VALUES(13,1,'初版',%s),(13,2,'修订草稿',%s);''', (Json(VERSION['fields']), Json(VERSION['fields'])))
            checklist_version_migration.install_physical(cur, 'inspection_table_qa_test')
            cur.execute('''INSERT INTO inspection_table_qa_test VALUES (13000,'沿用','原文',1),(13001,'预留','',1);
                DELETE FROM inspection_table_qa_test WHERE standard_id=13001;''')

        app = Flask(__name__)
        app.add_url_rule('/<int:table_id>/<int:version_id>', view_func=api.management_standard_excel, methods=['GET', 'POST'])
        client = app.test_client()

        @app.before_request
        def identify():
            g.current_user = {'id': 17}

        def upload(payload, token=None):
            return client.post('/13/2', data={'mode': 'preview' if token is None else 'confirm',
                               'preview_token': token or '', 'file': (BytesIO(payload), '导入.xlsx')})

        with patch.object(api, 'get_user_by_id', return_value={'id': 17}), patch.object(api, 'can_manage_system') as auth:
            auth.return_value = False
            self.assertEqual(client.get('/13/2').status_code, 403)
            self.assertEqual(upload(b'file').status_code, 403)
            auth.return_value = True
            template = client.get('/13/2').data
            data = fill(template, {'A2': '沿用', 'B2': '原文', 'A3': '新增'})
            preview = upload(data)
            self.assertEqual(preview.status_code, 200, preview.json)
            self.assertEqual(preview.json['count'], 2)
            token = preview.json['preview_token']
            self.assertEqual(upload(fill(template, {'B2': '另一个文件'}), token).status_code, 400)
            with conn, conn.cursor() as cur:
                cur.execute('UPDATE inspection_checklist_versions SET revision=revision+1 WHERE id=2')
            self.assertEqual(upload(data, token).status_code, 400)
            token = upload(data).json['preview_token']
            with conn, conn.cursor() as cur:
                cur.execute('SELECT count(*) AS n FROM inspection_table_qa_test')
                self.assertEqual(cur.fetchone()['n'], 1)
            result = upload(data, token)
            self.assertEqual(result.status_code, 200, result.json)
            self.assertEqual((result.json['first_id'], result.json['last_id']), (13001, 13002))
            self.assertEqual(upload(data, token).status_code, 400)
            self.assertIn('重复', upload(data).json['error'])
            with conn, conn.cursor() as cur:
                cur.execute('SELECT standard_id,checklist_version_id FROM checklist_standard_registry WHERE NOT is_deleted ORDER BY 1')
                self.assertEqual([tuple(r.values()) for r in cur.fetchall()], [(13000, 1), (13001, 2), (13002, 2)])
                cur.execute('SELECT active_version_id FROM inspection_tables')
                self.assertEqual(cur.fetchone()['active_version_id'], 1)
                cur.execute("SELECT actor_id, detail FROM checklist_version_events WHERE action='Excel 导入规范'")
                self.assertEqual(cur.fetchone()['detail']['standard_ids'], [13001, 13002])
                cur.execute("SELECT detail FROM checklist_version_events WHERE action='回收未使用规范编号'")
                self.assertEqual(cur.fetchone()['detail']['archived_data']['topic'], '预留')
                cur.execute('''INSERT INTO issues VALUES(13002);
                    UPDATE issues SET standard_id=13001;
                    DELETE FROM issues;
                    DELETE FROM inspection_table_qa_test WHERE standard_id IN (13001,13002);''')
                self.assertEqual(api.get_next_checklist_standard_id(cur, {'id': 13}, 'inspection_table_qa_test'), 13003)
                cur.execute("INSERT INTO inspection_table_qa_test VALUES (13998,'号段测试','',1)")
            overflow = fill(template, {'A2': '行一', 'A3': '行二'})
            preview = upload(overflow)
            result = upload(overflow, preview.json['preview_token'])
            self.assertEqual(result.status_code, 200, result.json)
            self.assertEqual(result.json['first_id'], 13999)
            self.assertEqual(api.standard_numbers.display(result.json['last_id']), '13A000')
