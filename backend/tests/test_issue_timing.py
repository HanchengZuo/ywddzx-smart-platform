from datetime import datetime, timedelta, timezone
import unittest

from issue_timing import measure, millis, SHANGHAI


def at(minutes):
    return datetime(2026, 12, 30, 9) + timedelta(minutes=minutes)


def event(minutes, action, target=''):
    occurred = at(minutes).replace(tzinfo=SHANGHAI).astimezone(timezone.utc)
    return dict(occurred_at=occurred, action_type=action, to_status=target)


class TimingTest(unittest.TestCase):
    def setUp(self):
        self.issue = dict(created_at=at(0), confirmed_at=at(3), audited_at=at(5),
                          audit_status='approved', read_at=at(100), station_manager_signed_at=at(15))

    def stages(self, clock):
        return [(row['stage'], (row['end_ms'] - row['start_ms']) // 60000) for row in clock['intervals']]

    def test_personal_confirmation_then_table_wait_then_signature(self):
        self.issue.update(inspector_completed_at=at(8), last_table_audit_at=at(12))
        clock = measure(self.issue, [event(18, 'issue_updated')], 'rectify')
        self.assertEqual(self.stages(clock), [('confirm', 3), ('audit', 2), ('record_confirm', 3),
                                             ('record_audit', 4), ('sign', 3)])
        self.assertEqual(clock['current_since_ms'], millis(at(15)))
        self.assertIsNone(clock['end_ms'])
        restricted = measure(self.issue, [], 'rectify', restricted=True)
        self.assertEqual(self.stages(restricted)[2], ('record_wait', 7))

    def test_backfilled_confirmation_and_missing_submission_do_not_inflate_rectification(self):
        self.issue.update(confirmed_at=None, inspector_completed_at=at(30), review_at=at(80))
        clock = measure(self.issue, [event(0, 'rectification_submitted')], 'closed')
        self.assertEqual(self.stages(clock), [('before_audit', 5), ('sign', 10), ('rectify_review', 65)])

    def test_return_and_new_round_stop_at_final_review_not_later_edits(self):
        events = [event(20, 'rectification_submitted'), event(25, 'review_submitted', '待整改'),
                  event(45, 'rectification_submitted'), event(58, 'review_transferred_to_quality'),
                  event(60, 'review_submitted', '已闭环'), event(75, 'issue_updated')]
        clock = measure(self.issue, events, 'closed')
        self.assertEqual(self.stages(clock)[-5:], [('rectify', 5), ('review', 5), ('rework', 20),
                                                  ('review', 13), ('quality', 2)])
        self.assertEqual(clock['end_ms'] - clock['start_ms'], 3600000)
        self.assertIsNone(clock['current_since_ms'])

    def test_rejection_ignores_later_signature_and_missing_legacy_confirmation(self):
        self.issue.update(audit_status='rejected', confirmed_at=None)
        clock = measure(self.issue, [], 'rejected')
        self.assertEqual(self.stages(clock), [('before_audit', 5)])
        self.assertEqual(clock['end_ms'], millis(at(5)))

    def test_non_oil_handoffs_and_missing_times(self):
        events = [event(19, 'rectification_submitted'), event(22, 'non_oil_area_review_passed'),
                  event(30, 'non_oil_field_review_requested'), event(50, 'non_oil_field_review_returned')]
        clock = measure(self.issue, events, 'department', non_oil=True)
        self.assertEqual(clock['current_since_ms'], millis(at(50)))
        self.assertEqual(self.stages(clock)[-3:], [('area', 3), ('department', 8), ('field', 20)])
        self.assertIsNone(measure(self.issue, [], 'department', non_oil=True)['current_since_ms'])
        self.assertIsNone(measure(self.issue, [], 'closed')['end_ms'])

    def test_appeal_and_audit_reset(self):
        events = [event(16, 'appeal_submitted'), event(19, 'appeal_area_approved'),
                  event(22, 'appeal_quality_approved')]
        clock = measure(self.issue, events, 'appeal_won')
        self.assertEqual(self.stages(clock)[-2:], [('appeal_area', 3), ('appeal_quality', 3)])
        self.assertEqual(clock['end_ms'], millis(at(22)))
        clock = measure(self.issue, [event(30, 'inspection_reset', '待审核')], 'audit')
        self.assertEqual(clock['current_since_ms'], millis(at(30)))
