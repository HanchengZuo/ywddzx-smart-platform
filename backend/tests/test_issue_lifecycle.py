import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace
import unittest

from app import get_db_connection, normalize_issue_row_for_response, serialize_issue_flow_history_event


class IssueLifecycleTests(unittest.TestCase):
    def test_assignment_transfers_only_unlocked_edit_and_delete_rights(self):
        row = dict(inspector_id=2, submitted_by=1, audit_status='pending', status='待整改')
        for uid, changes, allowed in [
            (1, {}, False), (2, {}, True), (2, {'audit_status': 'approved'}, False),
            (2, {'inspection_sign_status': '已签名确认'}, False),
            (2, {'rectification_result': '已整改'}, False), (1, {'inspector_id': None}, False),
        ]:
            data = normalize_issue_row_for_response(dict(row, **changes), {'id': uid, 'role': 'supervisor'})
            self.assertEqual(data['can_edit_issue'], allowed)
            self.assertEqual(data['can_delete_issue'], allowed)
            self.assertFalse(data['can_edit_issue_workflow'])
            self.assertNotIn('submitted_by', data)

    def test_edit_presentation_never_invents_a_status_change_or_old_values(self):
        data = dict(action_type='issue_updated', from_status='待整改', to_status='待整改',
                    note='问题内容、规范、照片或检查人信息已修改。')
        legacy = serialize_issue_flow_history_event(data)
        self.assertFalse(legacy['from_label'])
        self.assertFalse(legacy['note'])
        self.assertIn('未保存', legacy['history_notice'])
        event = serialize_issue_flow_history_event(dict(data, note=None, edit_changes={
            'description': ['原文', '新文'], 'photo': '更换', 'inspector_id': None}))
        self.assertEqual(event['changes'], [
            {'label': '问题描述', 'before': '原文', 'after': '新文'},
            {'label': '问题照片', 'action': '更换'}, {'label': '检查人 ID', 'action': '已修改'}])
        self.assertNotIn('edit_changes', event)

    @unittest.skipUnless(os.getenv('ISSUE_LIFECYCLE_DB_TEST') == '1', 'local PostgreSQL; rollback only')
    def test_database_edit_delta_and_reassignment(self):
        conn = get_db_connection()
        self.addCleanup(conn.close)
        self.addCleanup(conn.rollback)
        with conn.cursor() as cur:
            cur.execute("""SELECT id,description,inspector_id FROM issues WHERE inspector_id IS NOT NULL
                           AND COALESCE(submitted_by, inspector_id) = inspector_id LIMIT 1""")
            row = cur.fetchone()
            if not row:
                self.skipTest('Needs an issue fixture')
            cur.execute('SELECT id FROM users WHERE id<>%s LIMIT 1', (row['inspector_id'],))
            other = cur.fetchone()
            if not other:
                self.skipTest('Needs two inspectors')
            cur.execute("SELECT set_config('app.issue_edit',%s,true)", (str(row['id']),))
            cur.execute("SELECT COALESCE(MAX(id),0) AS id FROM inspection_issue_flow_history")
            start = cur.fetchone()['id']
            cur.execute('UPDATE issues SET description=description WHERE id=%s', (row['id'],))
            cur.execute("""UPDATE issues SET description=description||'!',inspector_id=%s,photo_path=photo_path||'.new'
                           WHERE id=%s RETURNING submitted_by""", (other['id'], row['id']))
            self.assertEqual(cur.fetchone()['submitted_by'], row['inspector_id'])
            cur.execute("""SELECT edit_changes FROM inspection_issue_flow_history
                           WHERE id>%s AND issue_id=%s AND action_type='issue_updated'""", (start, row['id']))
            self.assertEqual([x['edit_changes'] for x in cur.fetchall()], [{
                'description': [row['description'], row['description'] + '!'],
                'inspector_id': [row['inspector_id'], other['id']], 'photo': '更换'}])

    def test_audit_and_completion_are_not_mislabeled_as_review(self):
        for kind in ('audit_changed', 'inspection_signed', 'inspection_completed', 'issue_updated', 'status_changed'):
            event = serialize_issue_flow_history_event({'action_type': kind, 'round_no': 1})
            self.assertNotEqual(event['action_label'], '督导组提交复核')
            self.assertIsNone(event['round_no'])

    def test_automatic_audit_is_identifiable(self):
        event = serialize_issue_flow_history_event({'action_type': 'audit_changed', 'note': '自动审核：规则', 'result': '审核通过'})
        self.assertEqual(event['actor_display_name'], '系统自动审核')
        self.assertEqual(event['action_label'], '自动审核：审核通过')
        self.assertEqual(event['stage_label'], '问题审核（非申诉审核）')

    @unittest.skipUnless(os.environ.get('ISSUE_LIFECYCLE_DB_TEST') == '1', 'Requires local PostgreSQL, all changes rolled back')
    def test_migration_and_lifecycle_in_rollback_transaction(self):
        path = Path(__file__).parents[1] / 'migrations/versions/20260905_001_issue_lifecycle.py'
        spec = importlib.util.spec_from_file_location('lifecycle_migration', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            migration.op = SimpleNamespace(execute=cur.execute)
            migration.upgrade()
            cur.execute('SELECT COUNT(*) AS n FROM inspection_issue_flow_history')
            count = cur.fetchone()['n']
            migration.upgrade()
            cur.execute('SELECT COUNT(*) AS n FROM inspection_issue_flow_history')
            self.assertEqual(cur.fetchone()['n'], count)
            cur.execute('SELECT id, inspection_id FROM issues ORDER BY id DESC LIMIT 1')
            issue = cur.fetchone()
            if not issue:
                self.skipTest('Needs a local issue fixture')
            for decision in ('pending', 'approved', 'rejected', 'pending'):
                cur.execute('UPDATE issues SET audit_status=%s WHERE id=%s', (decision, issue['id']))
            cur.execute("SELECT result FROM inspection_issue_flow_history WHERE issue_id=%s AND action_type='audit_changed' ORDER BY id DESC LIMIT 3", (issue['id'],))
            self.assertEqual([r['result'] for r in cur.fetchall()], ['待审核', '审核否决', '审核通过'])
            cur.execute("UPDATE issues SET status='站经无法整改' WHERE id=%s", (issue['id'],))
            migration.upgrade()
            cur.execute('SELECT status FROM issues WHERE id=%s', (issue['id'],))
            self.assertEqual(cur.fetchone()['status'], '待整改')
            cur.execute("UPDATE inspections SET station_manager_signed_at=CURRENT_TIMESTAMP, sign_status='已签名确认' WHERE id=%s", (issue['inspection_id'],))
            cur.execute("SELECT action_type FROM inspection_issue_flow_history WHERE issue_id=%s ORDER BY id DESC LIMIT 1", (issue['id'],))
            self.assertEqual(cur.fetchone()['action_type'], 'inspection_signed')
        finally:
            conn.rollback()
            cur.close()
            conn.close()
