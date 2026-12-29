import unittest

import standard_numbers as ids


class StandardNumberTest(unittest.TestCase):
    def test_deleted_draft_tail_can_be_reclaimed_by_any_version(self):
        live = set(range(5000, 5040))
        self.assertEqual(ids.plan(5000, live, set(range(5040, 5090)), 2), [5040, 5041])
        self.assertEqual(ids.plan(5000, live, set(), 1), [5040])

    def test_only_explicitly_reusable_holes_are_filled(self):
        reserved = {5000, 5039, 5041, 5043}
        self.assertEqual(ids.plan(5000, reserved, {5040, 5042}, 4), [5040, 5042, 5044, 5045])

    def test_rollover_is_disjoint_and_round_trips(self):
        keys = ids.plan(5000, {5998}, set(), 3)
        self.assertEqual([ids.display(k) for k in keys], ['5999', '5A000', '5A001'])
        for offset, label in [(1999, '5A999'), (2000, '5B000'), (26999, '5Z999'), (27000, '5AA000')]:
            key = ids.number_at(5000, offset)
            self.assertEqual(ids.ordinal(key, 5000), offset)
            self.assertIsNone(ids.ordinal(key, 6000))
            self.assertEqual(ids.display(key), label)
            self.assertEqual(ids.decode(label.lower()), str(key))
        self.assertEqual(ids.decode('CS501'), 'CS501')
        self.assertEqual(ids.decode('5018'), '5018')
