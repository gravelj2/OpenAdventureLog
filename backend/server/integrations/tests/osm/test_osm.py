"""OpenStreetMap connection and contributions (fork, Phase 4). OSM's HTTP is mocked at the boundary."""

import json
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import defusedxml.ElementTree as SafeET
from django.test import override_settings
from rest_framework.test import APITestCase

from adventures.models import Location
from core.crypto import encrypt
from core.testing import make_user
from integrations.models import OsmConnection

API = 'https://api.openstreetmap.org'
OSM = dict(OSM_OAUTH_CLIENT_ID='client-1', OSM_OAUTH_CLIENT_SECRET='', OSM_URL='https://www.openstreetmap.org',
           OSM_API_URL=API, OSM_TOKEN_KEY='', OSM_OAUTH_REDIRECT_URI='')


def _response(status=200, body=None, text=None, content=None):
    response = MagicMock()
    response.status_code = status
    response.ok = status < 400
    if body is not None:
        response.json.return_value = body
        response.text = json.dumps(body)
    else:
        response.json.side_effect = ValueError
        response.text = text or ''
    response.content = content if content is not None else (response.text or '').encode()
    return response


CAFE = {'type': 'node', 'id': 42, 'version': 3, 'lat': 48.85, 'lon': 2.35,
        'tags': {'amenity': 'cafe', 'name': 'Café Lune', 'brand:wikidata': 'Q1'}}


class FakeOsm:
    """Answers the OSM API calls the client makes and records them."""

    def __init__(self, element=CAFE, map_elements=()):
        self.element = element
        self.map_elements = list(map_elements)
        self.calls = []

    def request(self, method, url, headers=None, timeout=None, data=None, params=None):
        self.calls.append((method, url, headers, data, params))
        path = url.split('/api/0.6/')[1]
        if path == 'user/details.json':
            return _response(body={'user': {'id': 7, 'display_name': 'mapper'}})
        if path == 'notes.json':
            return _response(body={'type': 'Feature', 'properties': {'id': 555}})
        if path == 'map.json':
            return _response(body={'elements': self.map_elements})
        if path == 'changeset/create':
            return _response(text='900')
        if path.endswith('/upload'):
            action = SafeET.fromstring(data)[0]
            item = action[0]
            new_id = '1001' if action.tag == 'create' else item.get('id')
            new_version = '1' if action.tag == 'create' else str(int(item.get('version')) + 1)
            return _response(content=(
                f'<diffResult><{item.tag} old_id="{item.get("id")}" new_id="{new_id}" '
                f'new_version="{new_version}"/></diffResult>'
            ).encode(), text='x')
        if path.endswith('.json'):
            return _response(body={'elements': [json.loads(json.dumps(self.element))]})
        raise AssertionError(f'unexpected {method} {url}')

    def uploads(self):
        return [SafeET.fromstring(call[3]) for call in self.calls if call[1].endswith('/upload')]

    def changeset_tags(self):
        body = next(call[3] for call in self.calls if call[1].endswith('changeset/create'))
        return {tag.get('k'): tag.get('v') for tag in SafeET.fromstring(body).iter('tag')}


@override_settings(**OSM)
class OsmTestBase(APITestCase):
    def setUp(self):
        self.user = make_user('mapper-owner')
        self.client.force_authenticate(self.user)
        self.fake = FakeOsm()
        patcher = patch('integrations.services.osm.api.requests.request', side_effect=self.fake.request)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.close = patch('integrations.services.osm.api.requests.put').start()
        self.addCleanup(patch.stopall)

    def connect(self):
        return OsmConnection.objects.create(
            user=self.user, osm_user_id=7, display_name='mapper', access_token=encrypt('tok'),
            scope='read_prefs write_api write_notes', api_url=API,
        )


class ConnectTests(OsmTestBase):
    def test_status_says_when_the_server_has_no_osm_app(self):
        with self.settings(OSM_OAUTH_CLIENT_ID=''):
            body = self.client.get('/api/integrations/osm/').json()
        self.assertFalse(body['configured'])
        self.assertFalse(body['connected'])

    def test_authorize_sends_pkce_and_state_and_the_callback_checks_them(self):
        url = self.client.post('/api/integrations/osm/authorize/').json()['authorize_url']
        query = parse_qs(urlsplit(url).query)
        self.assertTrue(url.startswith('https://www.openstreetmap.org/oauth2/authorize?'))
        self.assertEqual(query['client_id'], ['client-1'])
        self.assertEqual(query['code_challenge_method'], ['S256'])
        self.assertEqual(query['scope'], ['read_prefs write_api write_notes'])
        self.assertTrue(query['redirect_uri'][0].endswith('/settings/integrations/osm/callback'))
        state = query['state'][0]

        bad = self.client.post('/api/integrations/osm/callback/', {'code': 'c', 'state': 'other'})
        self.assertEqual(bad.json()['code'], 'osm.invalid_state')

        # A failed attempt used up the state: start again, then finish.
        state = parse_qs(urlsplit(
            self.client.post('/api/integrations/osm/authorize/').json()['authorize_url']
        ).query)['state'][0]
        with patch('integrations.services.osm.auth.requests.post',
                   return_value=_response(body={'access_token': 'tok', 'scope': 'write_api'})) as token:
            body = self.client.post('/api/integrations/osm/callback/', {'code': 'c', 'state': state}).json()
        sent = token.call_args.kwargs['data']
        self.assertEqual(sent['grant_type'], 'authorization_code')
        self.assertTrue(sent['code_verifier'])
        self.assertTrue(body['connected'])
        self.assertEqual(body['display_name'], 'mapper')
        connection = OsmConnection.objects.get(user=self.user)
        self.assertNotIn('tok', connection.access_token)
        self.assertEqual(connection.token, 'tok')

    def test_disconnect_forgets_and_revokes_the_token(self):
        self.connect()
        with patch('integrations.services.osm.auth.requests.post') as revoke:
            self.assertEqual(self.client.delete('/api/integrations/osm/').status_code, 204)
        self.assertEqual(revoke.call_args.kwargs['data']['token'], 'tok')
        self.assertFalse(OsmConnection.objects.exists())

    def test_a_new_key_or_server_asks_to_reconnect(self):
        self.connect()
        with self.settings(OSM_TOKEN_KEY='another key'):
            self.assertFalse(self.client.get('/api/integrations/osm/').json()['connected'])
            answer = self.client.post('/api/integrations/osm/notes/', {'lat': 1, 'lon': 2, 'text': 'x' * 20})
        self.assertEqual(answer.json()['code'], 'osm.reconnect_required')
        with self.settings(OSM_API_URL='https://master.apis.dev.openstreetmap.org'):
            answer = self.client.post('/api/integrations/osm/notes/', {'lat': 1, 'lon': 2, 'text': 'x' * 20})
        self.assertEqual(answer.json()['code'], 'osm.reconnect_required')

    def test_writes_need_a_connection(self):
        answer = self.client.post('/api/integrations/osm/notes/', {'lat': 1, 'lon': 2, 'text': 'x' * 20})
        self.assertEqual(answer.json()['code'], 'osm.not_connected')


class NoteTests(OsmTestBase):
    def test_a_note_is_posted_under_the_users_account(self):
        self.connect()
        answer = self.client.post('/api/integrations/osm/notes/',
                                  {'lat': 48.85, 'lon': 2.35, 'text': 'This café closed in 2026.'})
        self.assertEqual(answer.status_code, 201)
        self.assertEqual(answer.json(), {'id': 555, 'url': 'https://www.openstreetmap.org/note/555'})
        method, url, headers, data, _ = self.fake.calls[-1]
        self.assertEqual((method, url), ('POST', f'{API}/api/0.6/notes.json'))
        self.assertEqual(headers['Authorization'], 'Bearer tok')
        self.assertEqual(data['text'], 'This café closed in 2026.')

    def test_a_note_needs_real_text(self):
        self.connect()
        answer = self.client.post('/api/integrations/osm/notes/', {'lat': 1, 'lon': 2, 'text': 'closed'})
        self.assertEqual(answer.json()['code'], 'osm.note_too_short')


class EditTests(OsmTestBase):
    def edit(self, **body):
        payload = {'version': 3, 'changes': {'website': 'https://lune.example'}, 'comment': 'Website from the door sign'}
        payload.update(body)
        return self.client.post('/api/integrations/osm/elements/node/42/', payload, format='json')

    def test_reading_returns_the_live_tags(self):
        self.connect()
        body = self.client.get('/api/integrations/osm/elements/node/42/').json()
        self.assertEqual(body['version'], 3)
        self.assertEqual(body['tags']['name'], 'Café Lune')

    def test_an_edit_keeps_every_other_tag_and_closes_its_changeset(self):
        self.connect()
        answer = self.edit(verified_on_site=True)
        self.assertEqual(answer.status_code, 200, answer.content)
        self.assertEqual(answer.json()['changeset'], 900)
        self.assertEqual(answer.json()['version'], 4)
        node = self.fake.uploads()[0].find('modify/node')
        self.assertEqual(node.get('version'), '3')
        self.assertEqual(node.get('changeset'), '900')
        tags = {tag.get('k'): tag.get('v') for tag in node.iter('tag')}
        self.assertEqual(tags, {**CAFE['tags'], 'website': 'https://lune.example'})
        self.assertEqual(self.fake.changeset_tags()['comment'], 'Website from the door sign')
        self.assertEqual(self.fake.changeset_tags()['source'], 'survey')
        self.assertIn('/changeset/900/close', self.close.call_args.args[0])

    def test_removing_a_tag(self):
        self.connect()
        self.fake.element = {**CAFE, 'tags': {**CAFE['tags'], 'phone': '+33 1 00'}}
        self.assertEqual(self.edit(changes={'phone': ''}).status_code, 200)
        tags = {tag.get('k') for tag in self.fake.uploads()[0].iter('tag')}
        self.assertNotIn('phone', tags)

    def test_a_way_keeps_its_nodes(self):
        self.connect()
        self.fake.element = {'type': 'way', 'id': 42, 'version': 3, 'nodes': [1, 2, 3, 1], 'tags': CAFE['tags']}
        answer = self.client.post('/api/integrations/osm/elements/way/42/',
                                  {'version': 3, 'changes': {'cuisine': 'coffee_shop'}, 'comment': 'Menu on site'},
                                  format='json')
        self.assertEqual(answer.status_code, 200, answer.content)
        way = self.fake.uploads()[0].find('modify/way')
        self.assertEqual([nd.get('ref') for nd in way.iter('nd')], ['1', '2', '3', '1'])

    def test_a_stale_version_is_refused_with_the_new_state(self):
        self.connect()
        self.fake.element = {**CAFE, 'version': 4}
        answer = self.edit()
        self.assertEqual(answer.status_code, 409)
        self.assertEqual(answer.json()['code'], 'osm.conflict')
        self.assertEqual(answer.json()['element']['version'], 4)
        self.assertEqual(self.fake.uploads(), [])

    def test_only_listed_tags_with_valid_values_and_a_comment(self):
        self.connect()
        self.assertEqual(self.edit(changes={'amenity': 'bar'}).json()['code'], 'osm.invalid_tags')
        self.assertEqual(self.edit(changes={'website': 'javascript:alert(1)'}).json()['code'], 'osm.invalid_tags')
        self.assertEqual(self.edit(changes={'wheelchair': 'maybe'}).json()['code'], 'osm.invalid_tags')
        self.assertEqual(self.edit(changes={'phone': 'call us'}).json()['code'], 'osm.invalid_tags')
        self.assertEqual(self.edit(changes={'name': ''}).json()['code'], 'osm.invalid_tags')
        self.assertEqual(self.edit(comment='  ').status_code, 400)
        self.assertEqual(self.edit(changes={'website': None, 'name': 'Café Lune'}).json()['code'], 'osm.no_changes')
        self.assertEqual(self.fake.uploads(), [])


class CreateTests(OsmTestBase):
    def nearby(self, **body):
        payload = {'lat': 48.85, 'lon': 2.35, 'name': 'Cafe Lune'}
        payload.update(body)
        return self.client.post('/api/integrations/osm/nearby/', payload, format='json').json()

    def create(self, token, **body):
        payload = {'lat': 48.85, 'lon': 2.35, 'place_type': 'amenity=cafe', 'tags': {'name': 'Café Soleil'},
                   'comment': 'New café, opened this week', 'check_token': token}
        payload.update(body)
        return self.client.post('/api/integrations/osm/places/', payload, format='json')

    def test_nearby_lists_mapped_places_with_name_matches_first(self):
        self.connect()
        self.fake.map_elements = [
            {'type': 'node', 'id': 1, 'lat': 48.8501, 'lon': 2.35, 'tags': {'amenity': 'bench'}},
            {'type': 'node', 'id': 2, 'lat': 48.8502, 'lon': 2.35, 'tags': {'name': 'Café Lune', 'amenity': 'cafe'}},
            {'type': 'node', 'id': 3, 'lat': 48.8510, 'lon': 2.35, 'tags': {'name': 'Far away'}},
            {'type': 'node', 'id': 10, 'lat': 48.85, 'lon': 2.3500},
            {'type': 'node', 'id': 11, 'lat': 48.8500, 'lon': 2.3502},
            {'type': 'way', 'id': 5, 'nodes': [10, 11], 'tags': {'building': 'yes', 'shop': 'bakery'}},
        ]
        body = self.nearby()
        self.assertEqual([(c['type'], c['id']) for c in body['candidates']], [('node', 2), ('way', 5), ('node', 1)])
        self.assertTrue(body['candidates'][0]['same_name'])
        self.assertTrue(body['check_token'])

    def test_a_new_place_needs_the_nearby_check_for_that_spot(self):
        self.connect()
        self.assertEqual(self.create('').json()['code'], 'osm.nearby_check_required')
        token = self.nearby()['check_token']
        self.assertEqual(self.create(token, lat=48.86).json()['code'], 'osm.nearby_check_required')
        self.assertEqual(self.fake.uploads(), [])

    def test_a_new_place_is_one_node_with_its_kind_and_links_the_users_place(self):
        self.connect()
        place = Location.objects.create(user=self.user, name='Soleil')
        token = self.nearby()['check_token']
        answer = self.create(token, location_id=str(place.id), tags={'name': 'Café Soleil', 'opening_hours': 'Mo-Fr 08:00-16:00'})
        self.assertEqual(answer.status_code, 201, answer.content)
        self.assertEqual(answer.json()['url'], 'https://www.openstreetmap.org/node/1001')
        node = self.fake.uploads()[0].find('create/node')
        self.assertEqual(node.get('id'), '-1')
        tags = {tag.get('k'): tag.get('v') for tag in node.iter('tag')}
        self.assertEqual(tags, {'amenity': 'cafe', 'name': 'Café Soleil', 'opening_hours': 'Mo-Fr 08:00-16:00'})
        place.refresh_from_db()
        self.assertEqual((place.osm_type, place.osm_id), ('node', 1001))

    def test_a_new_place_needs_a_known_kind_and_a_name_and_only_your_own_place_is_linked(self):
        self.connect()
        token = self.nearby()['check_token']
        self.assertEqual(self.create(token, place_type='amenity=parking').json()['code'], 'osm.invalid_tags')
        self.assertEqual(self.create(token, tags={'website': 'https://x.example'}).json()['code'], 'osm.invalid_tags')
        other = Location.objects.create(user=make_user('someone-else'), name='Theirs')
        self.assertEqual(self.create(token, location_id=str(other.id)).status_code, 404)
        self.assertEqual(self.fake.uploads(), [])


class PlaceDetailsTests(OsmTestBase):
    """A linked place shows its OSM hours, website, phone and email (fork)."""

    def setUp(self):
        super().setUp()
        from django.core.cache import cache
        cache.clear()
        self.fake.element = {**CAFE, 'tags': {
            **CAFE['tags'], 'opening_hours': 'Mo-Fr 08:00-18:00', 'contact:website': 'https://lune.example',
            'phone': '+33 1 23 45 67 89',
        }}
        self.place = Location.objects.create(user=self.user, name='Café Lune', osm_type='node', osm_id=42)

    def details(self, place=None):
        return self.client.get(f'/api/locations/{(place or self.place).id}/osm-details/')

    def element_reads(self):
        return [call for call in self.fake.calls if call[1].endswith('node/42.json')]

    def test_reads_the_details_without_an_osm_account(self):
        answer = self.details()
        self.assertEqual(answer.status_code, 200, answer.content)
        self.assertEqual(answer.json(), {
            'type': 'node', 'id': 42, 'url': 'https://www.openstreetmap.org/node/42',
            'opening_hours': 'Mo-Fr 08:00-18:00', 'website': 'https://lune.example',
            'phone': '+33 1 23 45 67 89', 'email': None,
        })

    def test_reads_osm_once_until_an_edit(self):
        self.connect()
        self.details()
        self.details()
        self.assertEqual(len(self.element_reads()), 1)
        self.client.post('/api/integrations/osm/elements/node/42/',
                         {'version': 3, 'changes': {'phone': '+33 1 00 00 00 00'}, 'comment': 'Phone from the sign'},
                         format='json')
        reads = len(self.element_reads())
        self.details()
        self.assertEqual(len(self.element_reads()), reads + 1)

    def test_a_place_not_linked_to_osm(self):
        place = Location.objects.create(user=self.user, name='Pinned by hand')
        answer = self.details(place)
        self.assertEqual(answer.status_code, 404)
        self.assertEqual(answer.json()['code'], 'osm.not_linked')

    def test_someone_who_cannot_see_the_place(self):
        self.client.force_authenticate(make_user('stranger'))
        self.assertEqual(self.details().status_code, 404)
