"""Place details and descriptions come from Wikipedia only."""

from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from adventures.services.places.details import get_place_details
from core.results import ProviderResult
from core.testing import make_user


LOOKUP = 'adventures.services.places.details.lookup_places'
SUMMARY = 'adventures.services.places.details.fetch_summary'
LOUVRE = {
    'osm_type': 'way', 'osm_id': 1, 'name': 'Musée du Louvre', 'display_name': 'Musée du Louvre, Paris',
    'type': 'museum', 'category': 'tourism',
    'extratags': {'website': 'https://www.louvre.fr', 'phone': '+33 1 40 20 50 50',
                  'opening_hours': 'Mo,Th,Sa,Su 09:00-18:00', 'wikipedia': 'fr:Musée du Louvre'},
}


class PlaceDetailsTests(SimpleTestCase):
    @patch(SUMMARY)
    @patch(LOOKUP)
    def test_osm_tags_and_the_tagged_wikipedia_article(self, lookup, summary):
        lookup.return_value = ProviderResult(data=[LOUVRE])
        summary.return_value = ProviderResult(data='Le Louvre est un musée.')

        details = get_place_details('W1', fallback_query='Louvre', language='fr-FR')

        lookup.assert_called_once_with('W1', language='fr-FR')
        summary.assert_called_once_with('Musée du Louvre', language='fr-FR')
        self.assertEqual(details['website'], 'https://www.louvre.fr')
        self.assertEqual(details['phone_number'], '+33 1 40 20 50 50')
        self.assertEqual(details['opening_hours'], 'Mo,Th,Sa,Su 09:00-18:00')
        self.assertEqual(details['types'], ['museum'])
        self.assertEqual(details['description'], '### Background\n\nLe Louvre est un musée.')
        self.assertEqual(details['source'], 'osm+wikipedia')

    @patch(SUMMARY)
    @patch(LOOKUP)
    def test_a_reader_in_another_language_gets_their_own_wikipedia_first(self, lookup, summary):
        lookup.return_value = ProviderResult(data=[dict(LOUVRE, name='Louvre Museum')])
        summary.side_effect = [ProviderResult(data=None), ProviderResult(data='Le Louvre est un musée.')]

        details = get_place_details('W1', language='en')

        self.assertEqual([c.args[0] for c in summary.call_args_list], ['Louvre Museum', 'Musée du Louvre'])
        self.assertEqual(summary.call_args_list[1].kwargs['language'], 'fr')
        self.assertIn('Le Louvre', details['description'])

    @patch(SUMMARY, return_value=ProviderResult(data=None))
    @patch(LOOKUP)
    def test_osm_details_without_any_description_are_still_returned(self, lookup, _summary):
        lookup.return_value = ProviderResult(data=[{**LOUVRE, 'extratags': {'website': 'https://x.example'}}])

        details = get_place_details('W1')

        self.assertIsNone(details['description'])
        self.assertEqual(details['website'], 'https://x.example')
        self.assertEqual(details['source'], 'osm')

    @patch(SUMMARY)
    @patch(LOOKUP)
    def test_a_failed_lookup_falls_back_to_wikipedia_by_name(self, lookup, summary):
        lookup.return_value = ProviderResult(error='OpenStreetMap service error')
        summary.return_value = ProviderResult(data='The Louvre is a museum in Paris.')

        details = get_place_details('W1', fallback_query='Louvre')

        summary.assert_called_once_with('Louvre', language='en')
        self.assertEqual(details['source'], 'wikipedia')

    @patch(SUMMARY, return_value=ProviderResult(error='not found'))
    @patch(LOOKUP, return_value=ProviderResult(data=[]))
    def test_nothing_found_is_an_error(self, _lookup, _summary):
        self.assertIn('error', get_place_details('W1', fallback_query='Nowhere'))

    def test_a_place_id_is_required(self):
        self.assertEqual(get_place_details(''), {'error': 'place_id is required'})


class PlaceDetailsViewTests(TestCase):
    def test_an_id_that_is_not_an_osm_id_is_rejected(self):
        self.client.force_login(make_user('detailer'))
        for value in ('abc', 'ChIJN1t_tDeuEmsRUsoyG83frY4', 'W0', 'X12'):
            response = self.client.get('/api/places/details/', {'place_id': value})
            self.assertEqual(response.status_code, 400, value)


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
