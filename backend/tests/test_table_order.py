import unittest

from table_order import ordering, ISSUES, GROUPS, PHOTOS


class TableOrderingTests(unittest.TestCase):
    def test_default_is_a_stable_tie_breaker(self):
        self.assertEqual(ordering({'sort_by': 'station', 'sort_dir': 'asc'}, ISSUES),
                         's.station_name ASC NULLS LAST, i.id DESC')
        self.assertEqual(ordering({'sort_by': 'count', 'sort_dir': 'desc'}, GROUPS, 'latest_id DESC'),
                         'issue_total DESC NULLS LAST, latest_id DESC')

    def test_only_permitted_columns_and_directions(self):
        for key, direction in [('inspector', 'asc'), ('audit', 'asc'), ('id', 'desc, 1'),
                               ('station;--', 'asc'), (['id'], 'desc')]:
            self.assertEqual(ordering({'sort_by': key, 'sort_dir': direction}, PHOTOS, hide_inspector=True),
                             'i.id DESC')
