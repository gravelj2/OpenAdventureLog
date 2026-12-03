"""A place remembers the OpenStreetMap element it was picked from (osm_type + osm_id)."""

from unittest.mock import patch

from rest_framework.test import APITestCase

from adventures.models import Location
from adventures.services.quick_add import infer_lodging_type
from users.models import CustomUser


@patch('adventures.services.quick_add.reverse_geocode_service', return_value=None)
@patch('adventures.services.quick_add.fetch_place_details_for_quick_add', return_value=(None, {}))
class LocationOsmIdentityTests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username='osm-user', email='osm-user@example.com', password='testpassword123'
        )
        self.client.force_authenticate(user=self.user)
        self.place = {'name': 'Louvre', 'latitude': 48.8606, 'longitude': 2.3376}

    def quick_add(self, **extra):
        response = self.client.post('/api/locations/quick-add/', {**self.place, **extra}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        return Location.objects.get(id=response.json()['id'])

    def test_quick_add_reads_the_place_id(self, _details, _reverse):
        location = self.quick_add(place_id='W1')
        self.assertEqual((location.osm_type, location.osm_id), ('way', 1))

    def test_quick_add_prefers_explicit_fields(self, _details, _reverse):
        location = self.quick_add(place_id='W1', osm_type='node', osm_id=42)
        self.assertEqual((location.osm_type, location.osm_id), ('node', 42))

    def test_quick_add_without_an_osm_place_stores_nothing(self, _details, _reverse):
        location = self.quick_add(place_id='not-an-osm-id')
        self.assertEqual((location.osm_type, location.osm_id), (None, None))

    def test_create_edit_and_clear_through_the_api(self, _details, _reverse):
        created = self.client.post('/api/locations/', {**self.place, 'osm_type': 'way', 'osm_id': 1}, format='json')
        self.assertEqual(created.status_code, 201, created.content)
        self.assertEqual((created.json()['osm_type'], created.json()['osm_id']), ('way', 1))

        url = f"/api/locations/{created.json()['id']}/"
        self.assertEqual(self.client.patch(url, {'name': 'Le Louvre'}, format='json').json()['osm_id'], 1)
        cleared = self.client.patch(url, {'osm_type': None, 'osm_id': None}, format='json')
        self.assertEqual(cleared.status_code, 200, cleared.content)
        self.assertEqual((cleared.json()['osm_type'], cleared.json()['osm_id']), (None, None))

    def test_half_a_reference_is_rejected(self, _details, _reverse):
        for extra in ({'osm_type': 'way'}, {'osm_id': 1}, {'osm_type': 'way', 'osm_id': 0},
                      {'osm_type': 'area', 'osm_id': 1}):
            response = self.client.post('/api/locations/', {**self.place, **extra}, format='json')
            self.assertEqual(response.status_code, 400, extra)

        created = self.client.post('/api/locations/', {**self.place, 'osm_type': 'way', 'osm_id': 1}, format='json')
        response = self.client.patch(f"/api/locations/{created.json()['id']}/", {'osm_type': None}, format='json')
        self.assertEqual(response.status_code, 400)


class OsmLodgingTypeTests(APITestCase):
    def test_osm_lodging_types(self):
        self.assertEqual(infer_lodging_type('camp_site', ['camp_site']), 'campground')
        self.assertEqual(infer_lodging_type(None, ['guest_house']), 'bnb')
        self.assertEqual(infer_lodging_type(None, ['chalet']), 'cabin')
        self.assertEqual(infer_lodging_type('hotel', []), 'hotel')
