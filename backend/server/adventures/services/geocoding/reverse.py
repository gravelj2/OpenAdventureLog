from dataclasses import dataclass
from typing import Any, Dict, Optional

from adventures.providers.geocoding.osm import reverse_geocode as osm_reverse
from adventures.services.geocoding.matching import extract_iso_code
from adventures.services.geocoding.naming import extract_osm_location_name


# The error of a lookup where no provider answered at all (as opposed to one that found nothing).
UNAVAILABLE_MESSAGE = "Unable to reverse geocode location."


@dataclass
class ReverseGeocodeResult:
    data: Dict[str, Any]
    provider_used: Optional[str]


def reverse_geocode(
    lat: float,
    lon: float,
    user,
    language: Optional[str] = None,
) -> ReverseGeocodeResult:
    osm_payload = osm_reverse(lat, lon, language=language)
    if osm_payload.error:
        return ReverseGeocodeResult(data={"error": UNAVAILABLE_MESSAGE}, provider_used=None)

    osm_data = osm_payload.data
    osm_data["location_name"] = extract_osm_location_name(osm_data)
    result = extract_iso_code(user, osm_data, lat=lat, lon=lon)
    if isinstance(result, dict) and "error" not in result:
        result["provider_used"] = "osm"
        result["provider"] = "osm"
        return ReverseGeocodeResult(data=result, provider_used="osm")
    # OpenStreetMap answered, but the point matched no country: an error, but not "unavailable".
    return ReverseGeocodeResult(data=result, provider_used=None)
