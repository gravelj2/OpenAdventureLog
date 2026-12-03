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
    def test_osm_identity_and_tags_are_kept(self, mock_search):
        mock_search.return_value = ProviderResult(data=[{
            **PARK, "osm_type": "relation", "osm_id": 8398124, "type": "museum",
            "extratags": {"website": "https://example.org", "contact:phone": "+1 212 555 0100",
                          "opening_hours": "Tu-Su 10:00-17:00", "wikipedia": "en:Example Museum",
                          "image": "https://upload.wikimedia.org/x.jpg", "description": "A museum."},
        }])

        [result] = search_places("example museum").results

        self.assertEqual(result["place_id"], "R8398124")
        self.assertEqual((result["osm_type"], result["osm_id"]), ("relation", 8398124))
        self.assertEqual(result["types"], ["museum"])
        self.assertEqual(result["website"], "https://example.org")
        self.assertEqual(result["phone_number"], "+1 212 555 0100")
        self.assertEqual(result["opening_hours"], "Tu-Su 10:00-17:00")
        self.assertEqual(result["wikipedia"], "en:Example Museum")
        self.assertEqual(result["description"], "A museum.")
        self.assertEqual(result["photos"], ["https://upload.wikimedia.org/x.jpg"])

    @patch(OSM_SEARCH)
    def test_unsafe_or_missing_values_are_dropped(self, mock_search):
        mock_search.return_value = ProviderResult(data=[{
            **PARK, "osm_type": "area", "osm_id": 1, "type": "yes",
            "extratags": {"website": "javascript:alert(1)", "image": "ftp://x"},
        }])

        [result] = search_places("park").results

        self.assertIsNone(result["place_id"])
        self.assertEqual(result["types"], [])
        self.assertIsNone(result["website"])
        self.assertEqual(result["photos"], [])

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
    def test_a_point_on_a_road_does_not_claim_the_road(self, mock_reverse):
        mock_reverse.return_value = ProviderResult(data={
            "name": "Main Street", "display_name": "Main Street, Town", "lat": "1", "lon": "2",
            "osm_type": "way", "osm_id": 77, "category": "highway", "type": "residential",
        })

        [result] = search_places("1,2").results

        self.assertEqual((result["place_id"], result["osm_type"], result["osm_id"]), (None, None, None))

    @patch(OSM_REVERSE)
    def test_a_point_on_a_place_keeps_its_identity(self, mock_reverse):
        mock_reverse.return_value = ProviderResult(data={
            "name": "Cafe", "display_name": "Cafe, Town", "lat": "1", "lon": "2",
            "osm_type": "node", "osm_id": 5, "category": "amenity", "type": "cafe",
        })

        [result] = search_places("1,2").results

        self.assertEqual(result["place_id"], "N5")

    @patch(OSM_REVERSE)
    def test_an_unnamed_point_does_not_claim_an_identity(self, mock_reverse):
        mock_reverse.return_value = ProviderResult(data={
            "name": "", "display_name": "12, Rue X, Paris", "lat": "1", "lon": "2",
            "osm_type": "node", "osm_id": 6, "category": "amenity", "type": "bench",
        })

        [result] = search_places("1,2").results

        self.assertIsNone(result["place_id"])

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
