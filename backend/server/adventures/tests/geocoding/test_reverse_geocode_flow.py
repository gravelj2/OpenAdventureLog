from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from adventures.models import Location, Visit
from core.results import ProviderResult
from adventures.services.geocoding.reverse import reverse_geocode
from core.geo import make_point
from users.models import CustomUser
from worldtravel.models import City, Country, Region, VisitedCity, VisitedRegion

OSM_DATA = {
    'name': 'Eiffel Tower',
    'display_name': 'Eiffel Tower, Paris, France',
    'address': {'ISO3166-1': 'FR', 'ISO3166-2-lvl4': 'FR-IDF', 'city': 'Paris'},
}


class GeocodeFixtureMixin:
    def build_geography(self):
        self.user = CustomUser.objects.create_user(
            username='rg-user', email='rg-user@example.com', password='testpassword123'
        )
        self.country = Country.objects.create(name='France', country_code='FR', coordinates=make_point(2.2, 46.2))
        self.region = Region.objects.create(id='FR-IDF', name='Ile-de-France', country=self.country)
        self.city = City.objects.create(id='FR-IDF-1', name='Paris', region=self.region)


class ReverseGeocodeProviderFlowTests(GeocodeFixtureMixin, TestCase):
    def setUp(self):
        self.build_geography()

    def test_osm_result_is_matched(self):
        with patch('adventures.services.geocoding.reverse.osm_reverse',
                   return_value=ProviderResult(data=dict(OSM_DATA))) as osm:
            result = reverse_geocode(48.85, 2.29, self.user, language='fr')

        osm.assert_called_once_with(48.85, 2.29, language='fr')
        self.assertEqual(result.provider_used, 'osm')
        self.assertEqual(result.data['provider'], 'osm')
        self.assertEqual(result.data['location_name'], 'Eiffel Tower')
        self.assertEqual(result.data['region_id'], 'FR-IDF')
        self.assertEqual(result.data['city_id'], 'FR-IDF-1')

    def test_an_answer_that_matches_no_country_is_an_error_but_not_unavailable(self):
        data = {'name': 'Nowhere', 'display_name': 'Nowhere', 'address': {}}
        with patch('adventures.services.geocoding.reverse.osm_reverse', return_value=ProviderResult(data=data)):
            result = reverse_geocode(0.0, -160.0, self.user)

        self.assertIsNone(result.provider_used)
        self.assertIn('error', result.data)
        self.assertNotEqual(result.data['error'], 'Unable to reverse geocode location.')

    def test_when_osm_fails_the_result_is_an_error(self):
        with patch('adventures.services.geocoding.reverse.osm_reverse',
                   return_value=ProviderResult(error='OpenStreetMap service error')):
            result = reverse_geocode(48.85, 2.29, self.user)

        self.assertIsNone(result.provider_used)
        self.assertEqual(result.data, {'error': 'Unable to reverse geocode location.'})


class BackgroundGeocodeAssignTests(GeocodeFixtureMixin, TestCase):
    def setUp(self):
        self.build_geography()

    def _location(self, name, visited):
        location = Location.objects.create(user=self.user, name=name, coordinates=make_point(2.29, 48.85))
        if visited:
            now = timezone.now()
            Visit.objects.create(location=location, start_date=now - timedelta(days=3), end_date=now - timedelta(days=2))
        return location

    def _run(self, location):
        from adventures.services.geocoding.assignment import geocode_and_assign_location

        with patch('adventures.services.geocoding.reverse.osm_reverse',
                   return_value=ProviderResult(data=dict(OSM_DATA))):
            geocode_and_assign_location(str(location.id))
        location.refresh_from_db()

    def test_assigns_country_region_and_city_and_marks_a_visited_place(self):
        location = self._location('Tower', visited=True)

        self._run(location)

        self.assertEqual((location.country_id, location.region_id, location.city_id),
                         (self.country.pk, 'FR-IDF', 'FR-IDF-1'))
        self.assertTrue(VisitedRegion.objects.filter(user=self.user, region=self.region).exists())
        self.assertTrue(VisitedCity.objects.filter(user=self.user, city=self.city).exists())

    def test_a_place_that_was_not_visited_is_assigned_but_not_marked(self):
        location = self._location('Wishlist', visited=False)

        self._run(location)

        self.assertEqual(location.region_id, 'FR-IDF')
        self.assertFalse(VisitedRegion.objects.exists())
        self.assertFalse(VisitedCity.objects.exists())

    def test_a_place_without_coordinates_is_left_alone(self):
        location = Location.objects.create(user=self.user, name='Nowhere')

        with patch('adventures.services.geocoding.reverse.osm_reverse') as osm:
            from adventures.services.geocoding.assignment import geocode_and_assign_location
            geocode_and_assign_location(str(location.id))

        osm.assert_not_called()

    def test_a_geocoding_failure_is_swallowed(self):
        location = self._location('Broken', visited=True)

        with patch('adventures.services.geocoding.reverse.osm_reverse', side_effect=RuntimeError('boom')):
            from adventures.services.geocoding.assignment import geocode_and_assign_location
            geocode_and_assign_location(str(location.id))

        location.refresh_from_db()
        self.assertIsNone(location.region_id)


class GeocodeUnavailableTests(TestCase):
    """A background job must hear when no provider answered, so it can retry."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username='unavailable-user', email='unavailable-user@example.com', password='testpassword123'
        )
        self.location = Location.objects.create(user=self.user, name='Reine', coordinates=make_point(13.0, 67.9))

    def _unavailable(self):
        from adventures.services.geocoding.reverse import UNAVAILABLE_MESSAGE, ReverseGeocodeResult

        return patch(
            'adventures.services.geocoding.assignment.reverse_geocode_service',
            return_value=ReverseGeocodeResult(data={'error': UNAVAILABLE_MESSAGE}, provider_used=None),
        )

    def test_the_job_raises_when_no_provider_answers(self):
        from adventures.services.geocoding.assignment import GeocodeUnavailable, geocode_and_assign_location

        with self._unavailable(), self.assertRaises(GeocodeUnavailable):
            geocode_and_assign_location(str(self.location.id), raise_if_unavailable=True)

    def test_a_request_that_geocodes_never_raises(self):
        from adventures.services.geocoding.assignment import geocode_and_assign_location

        with self._unavailable():
            geocode_and_assign_location(str(self.location.id))
