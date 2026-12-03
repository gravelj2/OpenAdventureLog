from django.test import SimpleTestCase

from core.osm_ids import parse_ref, parse_short_id, short_id


class OsmIdTests(SimpleTestCase):
    def test_round_trip(self):
        for osm_type, prefix in (('node', 'N'), ('way', 'W'), ('relation', 'R')):
            self.assertEqual(short_id(osm_type, 123), f'{prefix}123')
            self.assertEqual(parse_short_id(f'{prefix}123'), (osm_type, 123))

    def test_strings_and_case_are_accepted(self):
        self.assertEqual(parse_ref('Way', '5'), ('way', 5))

    def test_unusable_values(self):
        for value in (None, '', 'W', 'W0', 'X1', 'w1', 'W-1', 'W1.5', 'ChIJ123', f'W{2 ** 63}'):
            self.assertIsNone(parse_short_id(value), value)
        for osm_type, osm_id in (('area', 1), ('way', 0), ('way', None), (None, 1), ('way', 'x'), ('way', 2 ** 63)):
            self.assertIsNone(parse_ref(osm_type, osm_id), (osm_type, osm_id))
            self.assertIsNone(short_id(osm_type, osm_id))
