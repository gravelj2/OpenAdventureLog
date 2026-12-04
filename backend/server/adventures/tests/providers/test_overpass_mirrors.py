from unittest.mock import MagicMock, patch

import requests
from django.core.cache import cache
from django.test import SimpleTestCase

from adventures.providers.recommendations import osm


def ok():
    r = MagicMock(status_code=200)
    r.json.return_value = {'elements': []}
    return r


class OverpassMirrorTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        osm._mirror_unavailable_until.clear()

    def test_failed_mirror_is_skipped_on_the_next_search(self):
        calls = []

        def post(url, **kw):
            calls.append(url)
            if url == osm.OVERPASS_URLS[0]:
                raise requests.exceptions.ReadTimeout('slow')
            return ok()

        with patch.object(osm.requests, 'post', side_effect=post):
            self.assertIsNone(osm.execute_overpass_query('q1', timeout=5, max_mirrors=2).error)
            osm.execute_overpass_query('q2', timeout=5, max_mirrors=2)
        self.assertEqual(calls, [osm.OVERPASS_URLS[0], osm.OVERPASS_URLS[1], osm.OVERPASS_URLS[1]])

    def test_timeout_is_a_total_budget_across_mirrors(self):
        with patch.object(osm.requests, 'post', side_effect=requests.exceptions.ConnectTimeout('x')) as post:
            result = osm.execute_overpass_query('q3', timeout=5, max_mirrors=3)
        self.assertTrue(result.error)
        for call in post.call_args_list:
            connect, read = call.kwargs['timeout']
            self.assertLessEqual(read, 5)

    def test_all_mirrors_cooling_down_fails_fast(self):
        with patch.object(osm.requests, 'post', side_effect=requests.exceptions.ConnectTimeout('x')):
            osm.execute_overpass_query('q4', timeout=5)
        with patch.object(osm.requests, 'post') as post:
            self.assertTrue(osm.execute_overpass_query('q5', timeout=5).error)
        post.assert_not_called()

    def test_a_mirror_answering_html_is_skipped(self):
        broken = MagicMock(status_code=200)
        broken.json.side_effect = ValueError('not JSON')
        calls = []

        def post(url, **kw):
            calls.append(url)
            return broken if url == osm.OVERPASS_URLS[0] else ok()

        with patch.object(osm.requests, 'post', side_effect=post):
            result = osm.execute_overpass_query('q6', timeout=10, max_mirrors=2)
        self.assertIsNone(result.error)
        self.assertEqual(calls, osm.OVERPASS_URLS[:2])

    def test_one_slow_mirror_leaves_time_for_the_next(self):
        with patch.object(osm.requests, 'post', side_effect=requests.exceptions.ReadTimeout('x')) as post:
            osm.execute_overpass_query('q7', timeout=15, max_mirrors=2)
        first_read = post.call_args_list[0].kwargs['timeout'][1]
        last_read = post.call_args_list[1].kwargs['timeout'][1]
        self.assertLessEqual(first_read, osm.MIRROR_READ_SECONDS)
        # The last mirror tried gets the rest of the budget.
        self.assertGreater(last_read, osm.MIRROR_READ_SECONDS)
        self.assertEqual(post.call_count, 2)

    def test_a_busy_mirror_is_tried_again_and_not_cooled_down(self):
        busy = MagicMock(status_code=502)
        answers = iter([busy, busy, ok()])

        with patch.object(osm.requests, 'post', side_effect=lambda url, **kw: next(answers)) as post, \
                patch.object(osm.time, 'sleep') as sleep:
            result = osm.execute_overpass_query('q8', timeout=20, max_mirrors=2)
        self.assertIsNone(result.error)
        sleep.assert_called_once_with(osm.BUSY_RETRY_PAUSE_SECONDS)
        self.assertEqual([c.args[0] for c in post.call_args_list], osm.OVERPASS_URLS[:2] + osm.OVERPASS_URLS[:1])
        self.assertEqual(osm._mirror_unavailable_until, {})
