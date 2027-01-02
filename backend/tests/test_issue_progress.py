import unittest
from unittest.mock import Mock

import app
import issue_progress


class IssueProgressTests(unittest.TestCase):
    def row(self, role='supervisor', **changes):
        data = dict(id=27, status='待整改', audit_status='approved', progress_mode='offline',
                    inspection_table_name='非油检查表（现场）', progress_record_completion=app.INSPECTION_COMPLETION_DONE,
                    inspection_sign_status='已签名确认', progress_appeal=None)
        data.update(changes)
        result = app.normalize_issue_row_for_response(data, {'role': role, 'id': 1})
        self.assertFalse(any(k.startswith('progress_') for k in result))
        self.assertEqual(result['progress'], app.issue_progress_for(data, app.display_issue_status(data), {'role': role}))
        return result['progress']['stage']

    def test_personal_confirmation_and_record_signature_are_different_gates(self):
        unsigned = dict(inspection_sign_status=None, progress_record_completion='待检查人确认')
        self.assertEqual(self.row(**unsigned, audit_status='pending'), 'confirm')
        self.assertEqual(self.row(**unsigned, audit_status='pending',
                                  inspection_completion_status=app.INSPECTION_COMPLETION_DONE), 'audit')
        self.assertEqual(self.row(**unsigned), 'record_confirm')
        self.assertEqual(self.row(inspection_sign_status=None, progress_blocked=True), 'record_audit')
        self.assertEqual(self.row(inspection_sign_status=None), 'sign')
        self.assertEqual(self.row(), 'rectify')

    def test_hidden_pending_issues_are_not_exposed_through_progress(self):
        for role in ('station_manager', *app.AREA_ROLES):
            self.assertEqual(self.row(role, inspection_sign_status=None, progress_blocked=True), 'record_wait')
            for audit, status in [('pending', '待整改'), ('rejected', '待整改'), ('approved', '待确认'),
                                  ('approved', '待审核'), ('approved', '已销毁')]:
                self.assertFalse(app.can_user_view_issue_flow_history(None, dict(role=role, station_id=1),
                                                                     dict(audit_status=audit, status=status, station_id=1)))
        self.assertFalse(app.can_user_view_issue_flow_history(None, dict(role='station_manager', station_id=1),
                                                             dict(audit_status='approved', station_id=2)))

    def test_non_oil_negative_opinion_is_not_a_return_until_relayed(self):
        for stage in (None, 'area', 'department', 'area_return', 'field'):
            result = self.row(status='待复核', progress_stage=stage, review_result='整改不通过')
            self.assertEqual(result, stage or 'area')
        for result in ('整改不通过', '驳回站级无法整改', '整改未通过'):
            self.assertEqual(self.row(review_result=result), 'rework')
        self.assertEqual(self.row(status='已闭环', progress_stage='department'), 'closed')
        self.assertEqual(self.row(status='站经无法整改'), 'unable')

    def test_delegated_review_and_quality_handoff(self):
        for name, owner in [('设备设施检查表（现场）', '发展计划部'), ('财务检查表', '财务部'),
                            ('现场检查明细表（视频）', '油气事业部'), ('计量稽查检查表', '督导中心')]:
            progress = app.issue_progress_for(dict(inspection_table_name=name,
                                                  checklist_mode='online' if '视频' in name else 'offline'),
                                              '待复核', None)
            self.assertEqual(progress, dict(stage='review', owner=owner))
        self.assertEqual(self.row(status='待复核', inspection_table_name='计量稽查检查表',
                                  quality_review_handoff_id=18), 'quality')

    def test_appeal_state_and_reset_override_old_events(self):
        for state, stage in [('area_pending', 'appeal_area'), ('quality_pending', 'appeal_quality'), (None, 'appeal')]:
            self.assertEqual(self.row(status='申诉中', progress_appeal=state), stage)
        self.assertEqual(self.row(appeal_rejected=True), 'appeal_return')
        self.assertEqual(self.row(progress_appeal='rejected'), 'appeal_return')
        self.assertEqual(self.row(audit_status='rejected', progress_appeal='approved'), 'appeal_won')
        self.assertEqual(self.row(audit_status='rejected'), 'rejected')
        self.assertEqual(self.row(audit_status='pending', progress_appeal='approved', progress_stage='field'), 'confirm')

    def test_clocks_are_specific_to_the_current_phase(self):
        issue = dict(id=27, audit_status='approved', inspection_sign_status='已签名确认',
                     quality_accept_source='automatic', audit_source='automatic')
        events = [dict(action_type=a) for a in ('rectification_submitted', 'review_submitted',
                                               'rectification_submitted', 'issue_updated')]
        for stage, allowed, clock in [('sign', False, 'acceptance'), ('rectify', True, 'appeal'),
                                     ('appeal_area', True, 'area_review'), ('appeal_quality', True, 'quality_review'),
                                     ('rectify', False, None), ('record_audit', True, None), ('closed', True, None)]:
            cur = Mock()
            cur.fetchone.return_value = dict(deadline_ms=1234, server_now_ms=1000)
            progress = dict(stage=stage)
            issue_progress.enrich_detail(cur, issue, progress, events, allowed)
            self.assertEqual(progress['rounds'], 2)
            self.assertTrue(progress['auto_sign'] and progress['auto_audit'])
            if clock:
                self.assertIn("'" + clock + "'", cur.execute.call_args.args[0])
                self.assertEqual(progress['deadline_ms'], 1234)
            else:
                cur.execute.assert_not_called()
                self.assertNotIn('deadline_ms', progress)
