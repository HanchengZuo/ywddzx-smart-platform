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
                INSERT INTO users VALUES (17, '管理员', 'test');
                CREATE TABLE inspection_tables(id integer PRIMARY KEY, table_code text, table_name text,
                    checklist_mode text, standard_id_base integer, description text, is_active boolean,
                    created_at timestamp, updated_at timestamp);
                CREATE TABLE inspection_table_qa_test(standard_id bigint UNIQUE, topic text, notes text);''')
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
            self.assertEqual((result.json['first_id'], result.json['last_id']), (13002, 13003))
            self.assertEqual(upload(data, token).status_code, 400)
            self.assertIn('重复', upload(data).json['error'])
            with conn, conn.cursor() as cur:
                cur.execute('SELECT standard_id,checklist_version_id FROM checklist_standard_registry WHERE NOT is_deleted ORDER BY 1')
                self.assertEqual([tuple(r.values()) for r in cur.fetchall()], [(13000, 1), (13002, 2), (13003, 2)])
                cur.execute('SELECT active_version_id FROM inspection_tables')
                self.assertEqual(cur.fetchone()['active_version_id'], 1)
                cur.execute('SELECT actor_id, detail FROM checklist_version_events')
                self.assertEqual(cur.fetchall(), [{'actor_id': 17, 'detail': {'count': 2, 'first_id': 13002, 'last_id': 13003}}])
                cur.execute("INSERT INTO inspection_table_qa_test VALUES (13998,'号段测试','',1)")
            too_many = upload(fill(template, {'A2': '行一', 'A3': '行二'}))
            self.assertEqual(too_many.status_code, 400)
            self.assertIn('仅余 1 个 ID', too_many.json['error'])
