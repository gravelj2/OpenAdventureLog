"""The OSM endpoints, User-Agent and the one-request-per-second limit for public Nominatim."""

from unittest.mock import MagicMock, patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from core import osm

LOCMEM = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'osm-limit'}}
DUMMY = {'default': {'BACKEND': 'django.core.cache.backends.dummy.DummyCache'}}


class FakeClock:
    def __init__(self):
        self.now = 1000.0
        self.slept = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.slept += seconds
        self.now += seconds
        # The shared slot expires with time, as it would in a real cache.
        if seconds >= osm.NOMINATIM_INTERVAL_SECONDS:
            cache.delete(osm._SLOT_KEY)


class EndpointTests(SimpleTestCase):
    @override_settings(NOMINATIM_URL='https://nominatim.example.org/')
    def test_nominatim_url_and_host(self):
        self.assertEqual(osm.nominatim_url('search'), 'https://nominatim.example.org/search')
        self.assertEqual(osm.nominatim_host(), 'nominatim.example.org')

    @override_settings(OSM_USER_AGENT='MyTrips (+https://example.org)')
    def test_headers_identify_the_app(self):
        self.assertEqual(osm.headers(), {'User-Agent': 'MyTrips (+https://example.org)'})
        self.assertEqual(osm.headers('de')['Accept-Language'], 'de')

    def test_the_default_user_agent_is_not_a_library_default(self):
        self.assertIn('OpenAdventureLog', osm.user_agent())

    @override_settings(OVERPASS_URLS=['https://overpass.example.org/api/interpreter'])
    def test_overpass_urls_come_from_settings(self):
        self.assertEqual(osm.overpass_urls(), ['https://overpass.example.org/api/interpreter'])


@override_settings(CACHES=LOCMEM, NOMINATIM_RATE_LIMIT=True, NOMINATIM_URL='https://nominatim.openstreetmap.org')
class NominatimLimitTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        osm._local_next_allowed = 0.0
        self.clock = FakeClock()
        patcher = patch.object(osm, 'time', self.clock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_calls_in_a_row_are_a_second_apart(self):
        self.assertTrue(osm.wait_for_nominatim())
        self.assertTrue(osm.wait_for_nominatim())
        self.assertTrue(osm.wait_for_nominatim())
        self.assertAlmostEqual(self.clock.slept, 2.0, places=2)

    def test_a_slot_taken_by_another_worker_is_waited_for(self):
        cache.add(osm._SLOT_KEY, 1, timeout=10)
        clock = self.clock

        def sleep(seconds):
            clock.now += seconds
            clock.slept += seconds
            if clock.slept >= 0.5:
                cache.delete(osm._SLOT_KEY)

        clock.sleep = sleep
        self.assertTrue(osm.wait_for_nominatim())
        self.assertGreaterEqual(self.clock.slept, 0.5)

    def test_gives_up_when_no_slot_comes_free(self):
        cache.add(osm._SLOT_KEY, 1, timeout=60)
        self.clock.sleep = lambda seconds: setattr(self.clock, 'now', self.clock.now + seconds)
        self.assertFalse(osm.wait_for_nominatim(max_wait=2))

    @override_settings(CACHES=DUMMY)
    def test_a_cache_that_stores_nothing_does_not_block(self):
        self.assertTrue(osm.wait_for_nominatim())
        self.assertTrue(osm.wait_for_nominatim())
        self.assertAlmostEqual(self.clock.slept, 1.0, places=2)

    @override_settings(NOMINATIM_URL='https://nominatim.example.org')
    def test_your_own_server_is_not_limited(self):
        for _ in range(5):
            self.assertTrue(osm.wait_for_nominatim())
        self.assertEqual(self.clock.slept, 0.0)


class ProviderUseTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    @override_settings(NOMINATIM_URL='https://nominatim.example.org', OSM_USER_AGENT='MyTrips')
    def test_place_search_uses_the_configured_server_and_user_agent(self):
        from adventures.providers.places import osm as places_osm

        response = MagicMock(status_code=200)
        response.json.return_value = []
        with patch.object(places_osm.requests, 'get', return_value=response) as get:
            places_osm.search_places('Louvre')
        self.assertEqual(get.call_args.args[0], 'https://nominatim.example.org/search')
        self.assertEqual(get.call_args.kwargs['headers']['User-Agent'], 'MyTrips')

    @override_settings(NOMINATIM_URL='https://nominatim.example.org', OSM_USER_AGENT='MyTrips')
    def test_reverse_geocode_uses_the_configured_server(self):
        from adventures.providers.geocoding import osm as geocoding_osm

        response = MagicMock(status_code=200)
        response.json.return_value = {'name': 'x'}
        with patch.object(geocoding_osm, 'is_resolvable', return_value=True) as resolvable, \
                patch.object(geocoding_osm.requests, 'get', return_value=response) as get:
            geocoding_osm.reverse_geocode(1.0, 2.0)
        resolvable.assert_called_once_with('nominatim.example.org')
        self.assertEqual(get.call_args.args[0], 'https://nominatim.example.org/reverse')
        self.assertEqual(get.call_args.kwargs['headers']['User-Agent'], 'MyTrips')

    def test_a_busy_limiter_is_an_error_not_a_request(self):
        from adventures.providers.places import osm as places_osm

        with patch.object(places_osm.osm, 'wait_for_nominatim', return_value=False), \
                patch.object(places_osm.requests, 'get') as get:
            result = places_osm.search_places('busy test')
        get.assert_not_called()
        self.assertEqual(result.error, osm.BUSY_MESSAGE)
