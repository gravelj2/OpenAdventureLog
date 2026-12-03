from django.test import SimpleTestCase

from adventures.services.recommendations.parsers import parse_overpass

ORIGIN = (48.85, 2.29)


class OverpassParserTests(SimpleTestCase):
    def test_node_way_and_relation(self):
        data = {
            'elements': [
                {'type': 'node', 'id': 1, 'lat': 48.0, 'lon': 2.0, 'tags': {'name': 'A', 'tourism': 'museum', 'wikidata': 'Q1'}},
                {'type': 'way', 'id': 2, 'center': {'lat': 0.0, 'lon': 0.0}, 'tags': {'name': 'B', 'leisure': 'park'}},
                {'type': 'relation', 'id': 3, 'center': {'lat': 1, 'lon': 1}, 'tags': {'official_name': 'C', 'amenity': 'cafe'}},
            ]
        }
        results = parse_overpass(data, ORIGIN, 'culture')
        self.assertEqual([r['id'] for r in results], ['osm:node:1', 'osm:way:2', 'osm:relation:3'])
        self.assertEqual([r['place_id'] for r in results], ['N1', 'W2', 'R3'])
        self.assertEqual((results[1]['osm_type'], results[1]['osm_id']), ('way', 2))
        self.assertTrue(results[0]['is_verified'])
        # A way centered on 0,0 keeps its coordinates instead of being dropped as falsy.
        self.assertEqual(results[1]['latitude'], 0.0)

    def test_filters(self):
        data = {
            'elements': [
                {'type': 'node', 'id': 1, 'lat': 1, 'lon': 1, 'tags': {'tourism': 'museum'}},
                {'type': 'node', 'id': 2, 'lat': 1, 'lon': 1, 'tags': {'name': 'X'}},
                {'type': 'node', 'id': 3, 'lat': 1, 'lon': 1, 'tags': {'name': 'X', 'tourism': 'hotel', 'disused': 'yes'}},
                {'type': 'node', 'id': 4, 'tags': {'name': 'X', 'tourism': 'hotel'}},
                {'type': 'other', 'id': 5},
            ]
        }
        self.assertEqual(parse_overpass(data, ORIGIN, 'lodging'), [])

    def test_address_and_image(self):
        data = {'elements': [{'type': 'node', 'id': 1, 'lat': 1, 'lon': 1, 'tags': {
            'name': 'X', 'tourism': 'hotel', 'addr:street': 'Main', 'addr:housenumber': '5', 'addr:city': 'Town',
            'image': 'https://img/x.jpg'}}]}
        [r] = parse_overpass(data, None, 'lodging')
        self.assertEqual(r['address'], 'Main 5, Town')
        self.assertEqual(r['photos'], ['https://img/x.jpg'])
        self.assertIsNone(r['distance_km'])

    def test_distance_from_origin(self):
        data = {'elements': [{'type': 'node', 'id': 1, 'lat': 48.86, 'lon': 2.29, 'tags': {'name': 'X', 'tourism': 'museum'}}]}
        [r] = parse_overpass(data, ORIGIN, 'culture')
        self.assertAlmostEqual(r['distance_km'], 1.11, places=2)
