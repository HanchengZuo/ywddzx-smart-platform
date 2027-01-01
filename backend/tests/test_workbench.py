import os
import unittest

from flask import g

import app as core
from workbench import Workbench, assignments, record_predicate, save_assignment


class WorkbenchTests(unittest.TestCase):
    def test_preview_is_root_only(self):
        with core.app.test_request_context('/api/workbench?preview=1'):
            g.current_user = {'id': 2, 'role': 'supervisor_manager'}
            response = core.app.make_response(core.app.view_functions['my_workbench']())
            self.assertEqual(response.status_code, 403)

    def test_special_record_filters_fail_closed(self):
        user = {'id': 3, 'role': 'station_manager'}
        for kind in ('mine_pending', 'ready_to_sign', 'unknown'):
            self.assertEqual(record_predicate(kind, user, 'done'), ('FALSE', []))

    def test_reject_invalid_tables_before_writing(self):
        for data in (None, {}, {'table_ids': [0]}, {'table_ids': [True]}, {'table_ids': ['1']}):
            self.assertEqual(save_assignment(None, {}, 3, data)[1], 400)


@unittest.skipUnless(os.getenv('ISSUE_LIFECYCLE_DB_TEST') == '1', 'Local PostgreSQL only')
class WorkbenchDatabaseTests(unittest.TestCase):
    def setUp(self):
        conn = core.get_db_connection()
        self.addCleanup(conn.close)
        self.addCleanup(conn.rollback)
        self.cur = conn.cursor()
        self.addCleanup(self.cur.close)
        self.cur.execute("""SELECT DISTINCT ON (role) id,role FROM users
            WHERE account_status='active' ORDER BY role,id""")
        self.users = {r['role']: core.get_user_by_id(self.cur, r['id']) for r in self.cur.fetchall()}
        self.cur.execute("""CREATE TEMP TABLE workbench_responsibilities
            (LIKE public.workbench_responsibilities INCLUDING DEFAULTS INCLUDING INDEXES) ON COMMIT DROP""")

    def test_counts_match_existing_inboxes(self):
        for role, user in self.users.items():
            with self.subTest(role=role):
                data = Workbench(self.cur, core, user).build()
                counts = {q['key']: q['count'] for q in data['queues']}
                if 'review' in counts:
                    self.assertEqual(counts['review'], core.get_my_pending_review_count_for_user(self.cur, user))
                if 'rectify' in counts:
                    self.assertEqual(counts['rectify'], core.get_my_pending_rectification_count_for_user(self.cur, user))
                    self.assertLessEqual(counts['returned'], counts['rectify'])
                if 'sign' in counts:
                    self.assertEqual(counts['sign'], core.get_inspection_sign_pending_count_for_user(self.cur, user))
                if 'team' in counts:
                    self.assertEqual(counts['team'], data['team']['pending'] + data['team']['backlog'])
                if role not in ('supervisor_manager', 'root'):
                    self.assertNotIn('audits', data)

    def test_audit_scope_personal_confirmation_and_reset(self):
        cur = self.cur
        root, manager = self.users['root'], self.users['supervisor_manager']
        uid = manager['id']
        cur.execute('SELECT id FROM inspection_tables ORDER BY id LIMIT 2')
        first, second = [t['id'] for t in cur.fetchall()]
        cur.execute('SELECT id FROM stations ORDER BY id LIMIT 1')
        station = cur.fetchone()['id']
        for table in ('inspections', 'issues', 'inspection_highlights', 'inspection_inspector_confirmations'):
            cur.execute(f'CREATE TEMP TABLE {table} ON COMMIT DROP AS SELECT * FROM public.{table} WITH NO DATA')
        cur.execute("""INSERT INTO inspections(id,inspector_id,inspector_completion_status)
            VALUES (1,%s,'待检查人确认'),(2,%s,'已确认完成')""", (uid, uid))
        cur.execute("""INSERT INTO inspection_inspector_confirmations(inspection_id,inspector_id,confirmed_at)
            VALUES (1,%s,now())""", (uid,))
        cur.executemany("""INSERT INTO issues(inspection_id,inspection_table_id,station_id,inspector_id,audit_status)
            VALUES (%s,%s,%s,%s,%s)""", [(1,first,station,uid,'pending'), (1,first,station,root['id'],'pending'),
                                         (2,second,station,uid,'pending'), (2,second,station,uid,'approved')])
        cur.executemany("""INSERT INTO inspection_highlights(inspection_table_id,station_id,inspector_id,audit_status)
            VALUES (%s,%s,%s,%s)""", [(first,station,uid,'pending'), (second,station,uid,'pending'),
                                      (first,station,uid,'rejected')])

        def counts(user):
            wb = Workbench(cur, core, user)
            wb.audits()
            return {q['key']: q['count'] for q in wb.data['queues']}

        all_tables = {'audit': 2, 'waiting': 1, 'highlights': 2}
        self.assertEqual(counts(manager), all_tables)
        body = dict(table_ids=[first, first], previous=[])
        self.assertEqual(save_assignment(cur, root, root['id'], body)[1], 404)
        self.assertIsNone(save_assignment(cur, root, uid, body))
        self.assertEqual([t['id'] for t in assignments(cur, uid)], [first])
        self.assertEqual(counts(manager), {'audit': 1, 'waiting': 1, 'highlights': 1})
        self.assertEqual(counts(root), all_tables)
        self.assertEqual(save_assignment(cur, root, uid, body)[1], 409)
        self.assertIsNone(save_assignment(cur, root, uid, dict(table_ids=[], previous=[first])))
        self.assertEqual(counts(manager), all_tables)
