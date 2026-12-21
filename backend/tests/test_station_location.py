import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from flask import g

import app as api
import station_location as location


SIZHUAN = dict(id=94, station_name='泗砖', region='松金片区', longitude=121.283703, latitude=31.098707)


class StationReferenceTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        cache = patch.object(location, '_catalogue', Path(directory.name) / 'test.json')
        cache.start()
        self.addCleanup(cache.stop)

    @patch.object(location, '_convert', return_value=[(121.283639, 31.098634)])
    def test_calibrated_reference_is_cached_by_coordinate_not_station_id(self, convert):
        pins = location.station_references([SIZHUAN, dict(SIZHUAN, latitude=None)])
        self.assertEqual(pins, [dict(id=94, station_name='泗砖', gps_longitude=121.279267, gps_latitude=31.10078)])
        self.assertEqual(convert.call_args.args[0], [(121.279203, 31.100707)])
        self.assertEqual(location.station_references([SIZHUAN]), pins)
        convert.assert_called_once()
        location.station_references([dict(SIZHUAN, longitude=121.283704)])
        self.assertEqual(convert.call_count, 2)

    @patch.object(location, '_convert')
    def test_failed_batch_never_publishes_partial_candidates_or_retries_in_a_loop(self, convert):
        rows = [dict(SIZHUAN, id=i, longitude=121.28 + .001 * i) for i in range(41)]
        convert.side_effect = [[(s['longitude'], s['latitude']) for s in rows[:40]], TimeoutError()]
        self.assertIsNone(location.station_references(rows))
        self.assertIsNone(location.station_references(rows))
        self.assertEqual([len(call.args[0]) for call in convert.call_args_list], [40, 1])
        self.assertIsNone(location.station_references(rows[:1]))

    @patch.object(location, 'sleep')
    @patch.object(location, '_convert', side_effect=[BlockingIOError(), [(121.283639, 31.098634)]])
    def test_rate_limited_batch_waits_and_retries_once(self, convert, sleep):
        self.assertEqual(location.station_references([SIZHUAN])[0]['id'], 94)
        self.assertEqual(convert.call_count, 2)
        sleep.assert_called_once_with(1)

    @patch.object(api, 'get_db_connection')
    @patch.object(api, 'has_permission', return_value=False)
    @patch.object(api, 'can_view_review_queue', return_value=False)
    @patch.object(api, 'station_references', return_value=[])
    def test_endpoint_checks_access_and_area_before_calibrating(self, references, review, submit, db):
        db.return_value.cursor.return_value.fetchall.return_value = [SIZHUAN, dict(SIZHUAN, id=5, region='另一个片区')]
        with api.app.test_request_context('/api/inspection-station-locations'):
            g.current_user = {'role': 'area_non_oil', 'id': 7}
            self.assertEqual(api.get_inspection_station_locations()[1], 403)
            references.assert_not_called()
            review.return_value = True
            with patch.object(api, 'non_oil_area_review_regions', return_value={'松金片区'}):
                self.assertEqual(api.get_inspection_station_locations().status_code, 200)
                references.assert_called_once_with([SIZHUAN])
            g.current_user = {'role': 'supervisor', 'id': 8}
            review.return_value = False
            submit.return_value = True
            references.return_value = None
            self.assertEqual(api.get_inspection_station_locations()[1], 503)
