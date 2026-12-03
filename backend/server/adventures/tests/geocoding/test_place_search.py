"""Place search: Nominatim text search for names, Nominatim reverse lookup for `lat,lon`."""

from unittest.mock import patch

from django.test import SimpleTestCase

from adventures.services.places.search import search_places
from core.results import ProviderResult

OSM_SEARCH = "adventures.services.places.search.osm_search"
OSM_REVERSE = "adventures.services.places.search.osm_reverse"

PARK = {
    "name": "Central Park",
    "display_name": "Central Park, Manhattan",
    "lat": "40.785091",
    "lon": "-73.968285",
    "importance": 0.4,
    "type": "park",
    "category": "leisure",
    "addresstype": "park",
}


class PlaceSearchTests(SimpleTestCase):
    @patch(OSM_REVERSE)
    @patch(OSM_SEARCH)
    def test_names_use_nominatim_search(self, mock_search, mock_reverse):
        mock_search.return_value = ProviderResult(data=[PARK])

        selection = search_places("central park")

        self.assertIsNone(selection.error)
        self.assertEqual(selection.provider_used, "osm")
        self.assertEqual(selection.providers_attempted, ["osm"])
        [result] = selection.results
        self.assertEqual(result["name"], "Central Park")
        self.assertEqual((result["lat"], result["lon"]), (40.785091, -73.968285))
        self.assertEqual((result["provider"], result["powered_by"]), ("osm", "nominatim"))
        self.assertNotIn("google_maps_url", result)
        mock_reverse.assert_not_called()

    @patch(OSM_SEARCH)
    def test_an_error_is_reported(self, mock_search):
        mock_search.return_value = ProviderResult(error="OpenStreetMap service error")

        selection = search_places("central park")

        self.assertEqual(selection.error, "OpenStreetMap service error")
        self.assertIsNone(selection.provider_used)
        self.assertEqual(selection.results, [])

    @patch(OSM_SEARCH)
    def test_no_results_is_reported(self, mock_search):
        mock_search.return_value = ProviderResult(data=[])

        selection = search_places("nowhere at all")

        self.assertEqual(selection.error, "No locations found for the given query.")

    def test_an_empty_query_is_rejected(self):
        self.assertEqual(search_places("   ").error, "Query parameter is required")

    @patch(OSM_SEARCH)
    @patch(OSM_REVERSE)
    def test_coordinates_use_the_reverse_lookup(self, mock_reverse, mock_search):
        mock_reverse.return_value = ProviderResult(data={
            "name": "Bethesda Terrace",
            "display_name": "Bethesda Terrace, Central Park, Manhattan",
            "lat": "40.7740",
            "lon": "-73.9708",
            "type": "attraction",
            "category": "tourism",
            "addresstype": "tourism",
            "address": {"city": "New York"},
        })

        selection = search_places(" 40.774, -73.9708 ", language="de")

        mock_reverse.assert_called_once_with(40.774, -73.9708, language="de")
        mock_search.assert_not_called()
        self.assertEqual(selection.provider_used, "osm")
        [result] = selection.results
        self.assertEqual(result["name"], "Bethesda Terrace")
        self.assertEqual(result["type"], "attraction")

    @patch(OSM_REVERSE)
    def test_a_point_with_nothing_there_is_reported(self, mock_reverse):
        mock_reverse.return_value = ProviderResult(data={"error": "Unable to geocode"})

        selection = search_places("0,-160")

        self.assertEqual(selection.results, [])
        self.assertEqual(selection.error, "No place found at these coordinates.")

    @patch(OSM_REVERSE)
    def test_a_failed_reverse_lookup_is_reported(self, mock_reverse):
        mock_reverse.return_value = ProviderResult(error="OpenStreetMap service error")

        self.assertEqual(search_places("1,2").error, "OpenStreetMap service error")

    @patch(OSM_REVERSE)
    @patch(OSM_SEARCH)
    def test_numbers_that_are_not_a_point_are_searched_as_text(self, mock_search, mock_reverse):
        mock_search.return_value = ProviderResult(data=[PARK])

        search_places("123,456")

        mock_reverse.assert_not_called()
        mock_search.assert_called_once()
