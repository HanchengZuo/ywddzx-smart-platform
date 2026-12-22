"""Exercise the feedback endpoints against an isolated PostgreSQL schema."""
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg2
from psycopg2.extras import RealDictCursor

import app as api


@unittest.skipUnless(os.getenv('FEEDBACK_DB_TEST') == '1', 'Requires isolated PostgreSQL')
class FeedbackBoardTests(unittest.TestCase):
    def setUp(self):
        config = api.get_db_config()
        if not config['dbname'].startswith('test_feedback_'):
            raise RuntimeError('Refusing non-test database')
        schema = 'feedback_' + uuid4().hex
        conn = psycopg2.connect(**config)
        conn.autocommit = True
        self.addCleanup(conn.close)
        cur = conn.cursor()
        cur.execute(f'CREATE SCHEMA {schema}; SET search_path TO {schema}')
        self.addCleanup(cur.execute, f'DROP SCHEMA {schema} CASCADE')
        cur.execute("CREATE TABLE users (id int PRIMARY KEY); INSERT INTO users VALUES (1),(2)")
        self.enterContext(patch.object(api, 'FEEDBACK_SCHEMA_READY', False))
        api.ensure_feedback_schema(cur)
        cur.execute("""
            INSERT INTO system_feedbacks (feedback_type,module,title,description,created_by,author_name,accepted_at)
            SELECT 'Bug反馈','巡检系统','反馈' || n,repeat('文', 150),2,'测试乙',NULL
            FROM generate_series(1,206) n;
            UPDATE system_feedbacks SET created_by=1,author_name='测试甲',accepted_at=now(),feedback_type='界面优化',
                module='其他',description='关键字 100%_UI' WHERE id=1;
            INSERT INTO system_feedback_comments(feedback_id,comment_text) VALUES (1,'一'),(1,'二'),(3,'三');
            INSERT INTO system_feedback_screenshots(feedback_id,file_path,sort_order)
                VALUES (1,'b.jpg',2),(1,'a.jpg',1),(2,'other.jpg',0)
        """)
        self.enterContext(patch.object(api, 'get_db_connection', side_effect=lambda: psycopg2.connect(
            **config, cursor_factory=RealDictCursor, options=f'-c search_path={schema}')))
        self.user = {'id': 1, 'role': 'area_safety'}
        self.enterContext(patch.object(api, 'verify_auth_token', return_value=(self.user, {})))
        self.enterContext(patch.object(api, 'touch_online_user_presence'))
        self.enterContext(patch.object(api, 'start_backup_scheduler_once'))
        self.client = api.app.test_client()
        self.headers = {'Authorization': 'Bearer fixture'}

    def listing(self, **params):
        resp = self.client.get('/api/feedbacks', query_string=params, headers=self.headers)
        self.assertEqual(resp.status_code, 200)
        return resp.get_json()

    def test_pages_summary_and_limits(self):
        result = self.listing()
        self.assertEqual(result['summary'], dict(total=206, accepted=1, comments=3, mine=1))
        self.assertEqual((result['page'], result['page_size'], result['total_pages']), (1, 10, 21))
        self.assertEqual([i['id'] for i in result['items']], list(range(206,196,-1)))
        row = result['items'][0]
        self.assertEqual(len(row['excerpt']), 120)
        self.assertTrue({'description','author_phone','screenshots','comments'}.isdisjoint(row))
        last = self.listing(page=9999, page_size=20)
        self.assertEqual((last['page'], last['total_pages'], len(last['items'])), (11,11,6))
        self.assertEqual(last['items'][-1]['id'], 1)
        self.assertEqual(self.listing(page_size=10000)['page_size'], 100)
        self.assertEqual(self.listing(page='bad', page_size='bad')['page'], 1)

    def test_find_old_entries_filter_before_paging_and_use_session_owner(self):
        for keyword in ['测试甲','100%_ui','#1','关键字']:
            result = self.listing(scope='mine', module='其他', status='accepted', keyword=keyword,
                                  feedback_type='界面优化', page=9)
            self.assertEqual((result['total'], result['page']), (1,1))
            self.assertEqual(result['summary']['total'], 206)
            self.assertEqual(result['items'][0]['id'], 1)
        self.assertEqual(self.listing(keyword='%_')['total'], 1)
        self.assertEqual(self.listing(keyword="' OR TRUE --")['items'], [])
        self.assertEqual(self.listing(scope='mine', status='pending')['total_pages'], 1)
        self.user.update(id=2, role='supervisor')
        self.assertEqual(self.listing(scope='mine', status='pending')['total'], 205)

    def test_sort_counts_and_detail_permissions(self):
        rows = self.listing(sort='discussed')['items']
        self.assertEqual([row['id'] for row in rows[:3]], [1,3,206])
        self.assertEqual((rows[0]['comment_count'], rows[0]['screenshot_count']), (2,2))
        self.assertEqual(self.listing(sort='oldest')['items'][0]['id'], 1)
        self.assertEqual(self.client.get('/api/feedbacks/1').status_code, 401)
        self.assertEqual(self.client.get('/api/feedbacks/999', headers=self.headers).status_code, 404)
        for role in ('area_safety', 'root'):
            self.user['role'] = role
            item = self.client.get('/api/feedbacks/1', headers=self.headers).get_json()['feedback']
            self.assertEqual([c['comment_text'] for c in item['comments']], ['一','二'])
            self.assertEqual([s['file_path'] for s in item['screenshots']], ['a.jpg','b.jpg'])
            self.assertEqual(item['can_accept'], role == 'root')
            self.assertEqual(item['can_delete'], role == 'root')
            self.assertEqual(item['comments'][0]['can_delete'], role == 'root')
