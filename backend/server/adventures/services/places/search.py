import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from adventures.providers.geocoding.osm import reverse_geocode as osm_reverse
from adventures.providers.places.osm import search_places as osm_search
from adventures.services.geocoding.naming import extract_osm_location_name
from core.osm_ids import parse_ref, short_id

# A reverse lookup answers with whatever is nearest, often a road, a building or an unnamed address
# point. Those are not the place someone clicked, so their OSM identity is not passed on (it would
# link the place to a road).
NOT_A_PLACE_CATEGORIES = frozenset({"highway", "building", "landuse", "boundary", "railway", "waterway", "place"})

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
    opening_hours: Optional[str]
    importance: Optional[float]
    photos: List[str]
    addresstype: Optional[str]
    provider: Optional[str]
    powered_by: Optional[str]
    osm_type: Optional[str] = None
    osm_id: Optional[int] = None
    wikipedia: Optional[str] = None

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
            "opening_hours": self.opening_hours,
            "importance": self.importance,
            "photos": self.photos,
            "addresstype": self.addresstype,
            "provider": self.provider,
            "powered_by": self.powered_by,
            "osm_type": self.osm_type,
            "osm_id": self.osm_id,
            "wikipedia": self.wikipedia,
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


def first_tag(tags: Dict[str, Any], *keys: str) -> Optional[str]:
    for key in keys:
        value = str(tags.get(key) or "").strip()
        if value:
            return value
    return None


def osm_contact_fields(tags: Dict[str, Any]) -> Dict[str, Optional[str]]:
    """Website, phone, opening hours and description from a place's OSM tags."""
    website = first_tag(tags, "website", "contact:website", "url")
    return {
        "website": website if website and website.startswith(("http://", "https://")) else None,
        "phone_number": first_tag(tags, "phone", "contact:phone"),
        "opening_hours": first_tag(tags, "opening_hours"),
        "description": first_tag(tags, "description"),
    }


def osm_place_types(item: Dict[str, Any]) -> List[str]:
    """e.g. ``["museum"]``. Quick add turns these into tags and reads lodging types from them."""
    kind = str(item.get("type") or "").strip()
    return [kind] if kind and kind != "yes" else []


def _normalize_osm_result(item: Dict[str, Any], name: Optional[str] = None) -> Dict[str, Any]:
    tags = item.get("extratags") if isinstance(item.get("extratags"), dict) else {}
    ref = parse_ref(item.get("osm_type"), item.get("osm_id"))
    contact = osm_contact_fields(tags)
    image = first_tag(tags, "image")
    return PlaceSearchResult(
        lat=_safe_float(item.get("lat")),
        lon=_safe_float(item.get("lon")),
        name=name or item.get("name"),
        display_name=item.get("display_name"),
        place_id=short_id(*ref) if ref else None,
        type=item.get("type"),
        types=osm_place_types(item),
        category=item.get("category"),
        description=contact["description"],
        website=contact["website"],
        phone_number=contact["phone_number"],
        opening_hours=contact["opening_hours"],
        importance=_safe_float(item.get("importance")),
        photos=[image] if image and image.startswith(("http://", "https://")) else [],
        addresstype=item.get("addresstype"),
        provider="osm",
        powered_by="nominatim",
        osm_type=ref[0] if ref else None,
        osm_id=ref[1] if ref else None,
        wikipedia=first_tag(tags, "wikipedia"),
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
    if data.get("category") in NOT_A_PLACE_CATEGORIES or not str(data.get("name") or "").strip():
        result.update(place_id=None, osm_type=None, osm_id=None)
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
