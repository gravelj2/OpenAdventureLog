from unittest.mock import patch

from django.test import SimpleTestCase

from adventures.services.recommendations.categories import get_category
from adventures.services.recommendations.search import build_overpass_query, get_recommendations
from core.errors import ServiceError
from core.results import ProviderResult

OSM = 'adventures.services.recommendations.search.osm_reco_provider.execute_overpass_query'


def node(i, name=None, **tags):
    return {'type': 'node', 'id': i, 'lat': 48.0 + i * 0.001, 'lon': 2.0,
            'tags': {'name': name or f'Place {i}', 'amenity': 'restaurant', **tags}}


class RecommendationSearchTests(SimpleTestCase):
    def run_search(self, **kw):
        return get_recommendations(48.0, 2.0, 5000, 'food', **kw)

    @patch(OSM)
    def test_overpass_results_are_returned_with_the_osm_budget(self, osm):
        osm.return_value = ProviderResult(data={'elements': [node(1)]})
        result = self.run_search()
        self.assertEqual(result['count'], 1)
        self.assertEqual(result['sources_used'], {'osm': 1})
        self.assertEqual(result['results'][0]['source'], 'osm')
        self.assertEqual(result['results'][0]['sources'], ['osm'])
        self.assertEqual((osm.call_args.kwargs['timeout'], osm.call_args.kwargs['max_mirrors']), (15, 3))
        self.assertEqual(result['warnings'], [])

    @patch(OSM)
    def test_overpass_failing_raises(self, osm):
        osm.return_value = ProviderResult(error='down')
        with self.assertRaises(ServiceError) as ctx:
            self.run_search()
        self.assertEqual((ctx.exception.status, ctx.exception.code), (503, 'upstream_error'))

    @patch(OSM)
    def test_no_places_is_an_empty_answer(self, osm):
        osm.return_value = ProviderResult(data={'elements': []})
        self.assertEqual(self.run_search()['count'], 0)

    @patch(OSM)
    def test_limit_and_ordering(self, osm):
        elements = [node(i) for i in range(1, 13)] + [node(20, 'Famous', wikidata='Q1', website='https://f')]
        osm.return_value = ProviderResult(data={'elements': elements})
        result = self.run_search(limit=5)
        scores = [r['quality_score'] for r in result['results']]
        self.assertEqual(len(scores), 5)
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(result['results'][0]['name'], 'Famous')
        self.assertEqual(result['sources_used'], {'osm': 13})

    @patch(OSM)
    def test_wide_radius_warns(self, osm):
        osm.return_value = ProviderResult(data={'elements': []})
        result = get_recommendations(48.0, 2.0, 20000, 'food')
        self.assertEqual(len(result['warnings']), 1)

    def test_unknown_category(self):
        with self.assertRaises(ServiceError):
            get_recommendations(0, 0, 100, 'nope')

    @patch(OSM)
    def test_alias_is_resolved(self, osm):
        osm.return_value = ProviderResult(data={'elements': []})
        result = get_recommendations(48.0, 2.0, 5000, 'tourism')
        self.assertEqual(result['category'], 'attractions')


class OverpassQueryTests(SimpleTestCase):
    def test_query_uses_every_selector_and_rounds_coordinates(self):
        query = build_overpass_query(get_category('culture'), 48.123456, 2.987654, 3000)
        self.assertIn('(around:3000,48.1235,2.9877)', query)
        self.assertIn('["tourism"~"^(museum|gallery)$"]', query)
        self.assertIn('["amenity"~"^(theatre|arts_centre)$"]', query)

    def test_radius_is_capped(self):
        self.assertIn('around:10000,', build_overpass_query(get_category('food'), 1, 1, 50000))
