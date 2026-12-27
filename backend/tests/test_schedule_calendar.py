from contextlib import closing
from datetime import date, datetime
from importlib import import_module
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import uuid

from flask import Flask, g
import psycopg2
from psycopg2.extras import RealDictCursor

from schedule_calendar import MANAGE_CALENDAR, annual_rows, download_year, register_schedule_calendar, run_sync


def published():
    # 2027 annual notice: holiday ranges and all five weekend make-up dates.
    ranges = [('元旦', 1, 1, 3), ('春节', 2, 5, 13), ('清明', 4, 3, 5),
              ('劳动节', 5, 1, 5), ('端午节', 6, 9, 9), ('中秋节', 9, 15, 15), ('国庆节', 10, 1, 7)]
    days = [dict(name=name, date=str(date(2027, m, d)), isOffDay=True)
            for name, m, first, last in ranges for d in range(first, last+1)]
    days.extend(dict(name='调休', date='2027-'+day, isOffDay=False)
                for day in ('01-31', '02-14', '05-08', '09-26', '10-09'))
    return dict(year=2027, papers=['https://www.gov.cn/zhengce/zhengceku/202611/content_7085102.htm'], days=days)


class CalendarTests(unittest.TestCase):
    def test_official_overrides_and_invalid_inputs(self):
        data = published()
        result = {d:work for d, work, _ in annual_rows(data, 2027)}
        self.assertEqual((len(result), sum(result.values())), (365, 248))
        self.assertTrue(result[date(2027, 1, 31)])
        self.assertFalse(result[date(2027, 2, 5)])
        for invalid in (dict(year=2028), dict(papers=[]), dict(days=data['days'][:16]),
                        dict(days=data['days'] * 2), dict(days=data['days'][:-2])):
            with self.assertRaises(ValueError):
                annual_rows({**data, **invalid}, 2027)

    def test_network_failure_is_not_a_weekend_only_calendar(self):
        with patch('schedule_calendar.urlopen', side_effect=TimeoutError) as fetch:
            self.assertEqual(download_year(2027), ([], 'offline'))
            self.assertEqual(fetch.call_count, 2)
        with patch('schedule_calendar.urlopen', side_effect=HTTPError('', 404, '', {}, None)):
            self.assertEqual(download_year(2028), ([], 'missing'))


@unittest.skipUnless(os.getenv('INSPECTION_SCHEDULE_DB_TEST') == '1', 'isolated database opt-in')
class CalendarDatabaseTests(unittest.TestCase):
    path = '/api/inspection-schedule/calendar'

    def connect(self):
        return psycopg2.connect(**self.config, cursor_factory=RealDictCursor,
                                options='-c search_path=' + self.schema)

    def setUp(self):
        from app import get_db_config
        self.config = get_db_config()
        self.assertTrue(self.config['dbname'].startswith('test_schedule_'))
        self.schema = 'calendar_' + uuid.uuid4().hex
        with closing(self.connect()) as conn, conn, conn.cursor() as cur:
            cur.execute(f'CREATE SCHEMA {self.schema}')
            cur.execute('CREATE TABLE quality_work_calendar(day date PRIMARY KEY,working boolean,source text)')
            migration = import_module('migrations.versions.20261227_001_calendar_sync')
            with patch.object(migration, 'op', cur):
                migration.upgrade()
            cur.execute("INSERT INTO quality_work_calendar VALUES ('2027-01-04',false,'protected')")
        self.permissions = {'view_inspection_schedule'}
        app = Flask(__name__)
        app.before_request(lambda: setattr(g, 'current_user', {'id': 2}))
        register_schedule_calendar(app, self.connect, lambda _, actor, key: key in self.permissions)
        self.client = app.test_client()
        clock = patch('schedule_calendar.shanghai_now', return_value=datetime(2026, 12, 29, 2))
        self.now = clock.start()
        self.addCleanup(clock.stop)
        network = patch('schedule_calendar.download_year', side_effect=lambda year:
                        (annual_rows(published(), year), 'ok') if year == 2027 else ([], 'offline'))
        self.fetch = network.start()
        self.addCleanup(network.stop)

    def tearDown(self):
        with closing(self.connect()) as conn, conn, conn.cursor() as cur:
            cur.execute(f'DROP SCHEMA {self.schema} CASCADE')

    def test_midnight_rollover_and_multi_worker_timer(self):
        self.now.return_value = datetime(2026, 12, 29, 1, 59)
        with closing(self.connect()) as conn:
            self.assertFalse(run_sync(conn))
        self.now.return_value = datetime(2026, 12, 29, 2)
        with closing(self.connect()) as conn, closing(self.connect()) as other:
            self.assertTrue(run_sync(conn))
            self.assertFalse(run_sync(other, manual=True))
        with closing(self.connect()) as conn:
            self.assertFalse(run_sync(conn))
        self.assertEqual(self.fetch.call_count, 2)
        self.assertEqual(self.client.get(self.path).status_code, 403)
        self.permissions.add(MANAGE_CALENDAR)
        data = self.client.get(self.path).json
        self.assertEqual(data['results']['2027']['changed'], 364)
        self.assertEqual(data['years'][1]['working'], 247)
        self.now.return_value = datetime(2027, 1, 1, 9)
        with closing(self.connect()) as conn:
            self.assertTrue(run_sync(conn))
        data = self.client.get(self.path).json
        self.assertEqual(data['results']['2027']['changed'], 0)
        self.assertEqual(data['years'][1]['expected'], 366)
        self.assertEqual(data['years'][1]['days'], 0)

    def test_edit_permissions_and_disabled_timer_with_manual_override(self):
        self.permissions.update({'edit_inspection_schedule', 'manage_inspection_schedule_lock_policy',
                                 'manage_inspection_schedule_pending_policy'})
        self.assertEqual(self.client.get(self.path).status_code, 403)
        self.assertEqual(self.client.post(self.path).status_code, 403)
        self.assertEqual(self.client.put(self.path).status_code, 403)
        self.fetch.assert_not_called()
        self.permissions = {MANAGE_CALENDAR}
        self.assertEqual(self.client.get(self.path).json['run_at'], '02:00')
        self.assertEqual(self.client.put(self.path, json=dict(enabled=False, run_at='24:30')).status_code, 400)
        saved = self.client.put(self.path, json=dict(enabled=False, run_at='01:00')).json
        self.assertFalse(saved['enabled'])
        with closing(self.connect()) as conn:
            self.assertFalse(run_sync(conn))
        self.assertTrue(self.client.post(self.path).json['manual'])
        self.assertEqual(self.client.get(self.path).json['years'][1]['days'], 365)
        self.permissions.clear()
        self.assertEqual(self.client.get(self.path).status_code, 403)
