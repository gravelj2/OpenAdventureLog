import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from adventures.providers.geocoding.osm import reverse_geocode as osm_reverse
from adventures.providers.places.osm import search_places as osm_search
from adventures.services.geocoding.naming import extract_osm_location_name

COORDINATES_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


@dataclass
class PlaceSearchResult:
    lat: Optional[float]
    lon: Optional[float]
    name: Optional[str]
    display_name: Optional[str]
    place_id: Optional[str]
    type: Optional[str]
    types: List[str]
    category: Optional[str]
    description: Optional[str]
    website: Optional[str]
    phone_number: Optional[str]
    importance: Optional[float]
    photos: List[str]
    addresstype: Optional[str]
    provider: Optional[str]
    powered_by: Optional[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "lat": self.lat,
            "lon": self.lon,
            "name": self.name,
            "display_name": self.display_name,
            "place_id": self.place_id,
            "type": self.type,
            "types": self.types,
            "category": self.category,
            "description": self.description,
            "website": self.website,
            "phone_number": self.phone_number,
            "importance": self.importance,
            "photos": self.photos,
            "addresstype": self.addresstype,
            "provider": self.provider,
            "powered_by": self.powered_by,
        }


@dataclass
class ProviderSearchResult:
    provider_used: Optional[str]
    providers_attempted: List[str] = field(default_factory=list)
    results: List[Dict[str, Any]] = field(default_factory=list)
    error: Optional[str] = None


def _safe_float(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _normalize_osm_result(item: Dict[str, Any], name: Optional[str] = None) -> Dict[str, Any]:
    return PlaceSearchResult(
        lat=_safe_float(item.get("lat")),
        lon=_safe_float(item.get("lon")),
        name=name or item.get("name"),
        display_name=item.get("display_name"),
        place_id=None,
        type=item.get("type"),
        types=[],
        category=item.get("category"),
        description=None,
        website=None,
        phone_number=None,
        importance=_safe_float(item.get("importance")),
        photos=[],
        addresstype=item.get("addresstype"),
        provider="osm",
        powered_by="nominatim",
    ).to_dict()


def _parse_coordinates(query: str) -> Optional[tuple]:
    """``lat,lon`` as floats, or None when the query is not a point on Earth."""
    match = COORDINATES_RE.match(query or "")
    if not match:
        return None
    lat, lon = float(match.group(1)), float(match.group(2))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return lat, lon


def _search_point(lat: float, lon: float, language: Optional[str]) -> ProviderSearchResult:
    """What is at a point: Nominatim's reverse lookup, since its text search does not read coordinates."""
    payload = osm_reverse(lat, lon, language=language)
    if payload.error:
        return ProviderSearchResult(provider_used=None, providers_attempted=["osm"], error=payload.error)
    data = payload.data or {}
    if not data or data.get("error"):
        return ProviderSearchResult(
            provider_used=None, providers_attempted=["osm"], error="No place found at these coordinates."
        )
    result = _normalize_osm_result(data, name=extract_osm_location_name(data))
    return ProviderSearchResult(provider_used="osm", providers_attempted=["osm"], results=[result])


def search_places(
    query: str,
    max_results: int = 20,
    language: Optional[str] = None,
) -> ProviderSearchResult:
    normalized_query = str(query or "").strip()
    if not normalized_query:
        return ProviderSearchResult(
            provider_used=None,
            results=[],
            error="Query parameter is required",
        )

    point = _parse_coordinates(normalized_query)
    if point:
        return _search_point(point[0], point[1], language)

    payload = osm_search(normalized_query, limit=max_results, language=language)
    if payload.error:
        return ProviderSearchResult(provider_used=None, providers_attempted=["osm"], error=payload.error)
    results = [_normalize_osm_result(item) for item in payload.data or []]
    if not results:
        return ProviderSearchResult(
            provider_used=None, providers_attempted=["osm"], error="No locations found for the given query."
        )
    return ProviderSearchResult(provider_used="osm", providers_attempted=["osm"], results=results)
