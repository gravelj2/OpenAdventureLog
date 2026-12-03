"""Place details and descriptions come from Wikipedia only."""

from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from adventures.services.places.details import get_place_details
from core.results import ProviderResult
from core.testing import make_user


class PlaceDetailsTests(SimpleTestCase):
    @patch('adventures.services.places.details.fetch_summary')
    def test_the_wikipedia_summary_becomes_the_description(self, summary):
        summary.return_value = ProviderResult(data='The Louvre is a museum in Paris.')

        details = get_place_details('W123', fallback_query='Louvre', language='fr')

        summary.assert_called_once_with('Louvre', language='fr')
        self.assertEqual(details['description'], '### Background\n\nThe Louvre is a museum in Paris.')
        self.assertEqual((details['source'], details['provider_used']), ('wikipedia', 'wikipedia'))
        self.assertNotIn('google_maps_url', details)

    @patch('adventures.services.places.details.fetch_summary')
    def test_no_summary_is_an_error(self, summary):
        summary.return_value = ProviderResult(error='not found')

        self.assertIn('error', get_place_details('W123', fallback_query='Nowhere'))

    def test_a_place_id_is_required(self):
        self.assertEqual(get_place_details(''), {'error': 'place_id is required'})


class DescriptionViewTests(TestCase):
    def setUp(self):
        self.client.force_login(make_user('describer'))

    @patch('adventures.views.places.WikipediaDescriptionService.get_description')
    def test_an_old_source_parameter_still_gets_wikipedia(self, describe):
        describe.return_value = {'title': 'Louvre', 'extract': 'A museum.', 'lang': 'en'}

        response = self.client.get('/api/places/description/', {'name': 'Louvre', 'source': 'google'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['extract'], 'A museum.')
        describe.assert_called_once()

    @patch('adventures.views.places.WikipediaDescriptionService.get_description', return_value=None)
    def test_nothing_found_is_404(self, _describe):
        response = self.client.get('/api/places/description/', {'name': 'Nowhere'})
        self.assertEqual(response.status_code, 404)


class PhotoProxyRemovedTests(TestCase):
    def test_the_google_photo_route_is_gone(self):
        self.client.force_login(make_user('photo-seeker'))
        response = self.client.get('/api/places/photo/', {'name': 'places/abc/photos/1'})
        self.assertEqual(response.status_code, 404)
