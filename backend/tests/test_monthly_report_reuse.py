import unittest
from datetime import date
from unittest.mock import MagicMock, patch

import app
import report_monthly as monthly


class MonthlyReportTest(unittest.TestCase):
    def test_full_month_including_leap_day_and_december(self):
        self.assertEqual(monthly.calendar_options({'date_to': '2024-02-16'}),
                         {'date_from': '2024-02-01', 'date_to': '2024-02-29'})
        self.assertEqual(monthly.calendar_options({'date_from': '2026-10-04'}, '2026-12'),
                         {'date_from': '2026-12-01', 'date_to': '2026-12-31'})
        for invalid in ['2026-13', '2026-02-18', '2026-00', '']:
            with self.assertRaises(ValueError):
                monthly.calendar_options({}, invalid)
        self.assertNotIn('on_site_service', monthly.TYPES)
        self.assertNotIn('quality_measurement', monthly.TYPES)

    def setUp(self):
        self.profile = {'key': 'v1'}
        self.rows = [{'id': 1, 'description': '原描述'}]
        self.inputs = dict(rows=self.rows, visits=[{'inspection_id': 3}], settings={})
        self.cached = {'generation_context': {}}
        self.cur = MagicMock()
        for name, value in [
            ('app.report_profiles.select', self.profile), ('app.resolve_report_profiles', {}),
            ('app.get_active_inspection_report_job', None), ('app.get_inspection_report_snapshot', self.cached),
            ('app.get_report_workspace', {'revision': 7}), ('app.get_inspection_report_job', {'task_id': 'new'}),
            ('safety_report_analysis.load_settings', {'settings': {}}), ('app.fetch_safety_requirements', []),
            ('app.fetch_safety_phrases', []), ('report_monthly.read_inputs', self.inputs),
        ]:
            stub = patch(name, return_value=value)
            stub.start()
            self.addCleanup(stub.stop)

    def sign(self, kind):
        self.cached['generation_context']['monthly_signature'] = monthly.signature(
            kind, date(2026, 12, 1), self.profile, self.inputs)

    def queue(self, kind):
        return app.queue_or_get_inspection_report_job(
            self.cur, {'id': 5}, kind, '2026-12', True, monthly.calendar_options({}, '2026-12'))

    def test_reuse_precedes_job_even_for_old_clients_sending_force(self):
        for kind in monthly.TYPES:
            with self.subTest(kind=kind):
                if kind == 'equipment_facilities':
                    self.inputs.update(excluded=set(), topics={('site', 1): 'topic'})
                if kind == 'non_oil':
                    self.inputs.update(excluded=set(), selected=self.rows, categories={}, key_categories={})
                if kind == 'safety_quality':
                    self.inputs.update(catalog=[])
                self.sign(kind)
                self.cur.reset_mock()
                self.assertEqual(self.queue(kind), (self.cached, None, False))
                self.assertEqual(self.cur.execute.call_count, 1)
                self.assertIn('pg_advisory_xact_lock', self.cur.execute.call_args.args[0])
                self.rows[0]['description'] += '已更新'
                self.assertTrue(self.queue(kind)[2])
                self.inputs.clear()
                self.inputs.update(rows=self.rows, visits=[], settings={})

    def test_no_signature_or_changed_configuration_requires_new_job(self):
        self.assertTrue(self.queue('finance')[2])
        self.inputs.update(selected=self.rows, excluded=set(), categories={}, key_categories={})
        self.sign('non_oil')
        self.inputs['excluded'].add(1)
        self.assertTrue(self.queue('non_oil')[2])
        self.sign('non_oil')
        self.inputs['key_categories'][1] = {'category': '月度盘点'}
        self.assertTrue(self.queue('non_oil')[2])
        self.sign('non_oil')
        self.inputs['key_categories'][1]['updated_at'] = '2026-12-30'
        self.assertFalse(self.queue('non_oil')[2])
        self.inputs['visits'].append({'inspection_id': 4})
        self.assertTrue(self.queue('non_oil')[2])
