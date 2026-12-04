"""Find places worth visiting near a point, from OpenStreetMap (Overpass)."""

import logging
from typing import Any, Dict, List

from adventures.providers.recommendations import osm as osm_reco_provider
from core.errors import ServiceError

from .categories import Category, get_category, resolve_category_key
from .parsers import parse_overpass
from .scoring import score_place

logger = logging.getLogger(__name__)

MAX_OVERPASS_RADIUS_M = 10000
DEFAULT_LIMIT = 30
MAX_LIMIT = 50


def build_overpass_query(category: Category, lat: float, lon: float, radius: float) -> str:
    """Rounded coordinates make nearby searches share a cache entry."""
    radius = int(min(radius, MAX_OVERPASS_RADIUS_M))
    around = f'(around:{radius},{round(lat, 4)},{round(lon, 4)})'
    selectors = '\n'.join(f'  nwr["{tag}"~"^({pattern})$"]{around};' for tag, pattern in category.osm_selectors)
    return f'[out:json][timeout:8];\n(\n{selectors}\n);\nout center tags 80;'


def get_recommendations(
    lat: float,
    lon: float,
    radius: float,
    category: str,
    limit: int = DEFAULT_LIMIT,
) -> Dict[str, Any]:
    spec = get_category(category)
    if spec is None:
        raise ServiceError(f'Unknown category: {category}', code='validation_error')

    category_key = resolve_category_key(category)
    limit = max(1, min(limit, MAX_LIMIT))
    origin = (float(lat), float(lon))
    warnings: List[str] = []

    if radius > MAX_OVERPASS_RADIUS_M:
        warnings.append('OpenStreetMap results are limited to a 10 km radius.')
    query = build_overpass_query(spec, origin[0], origin[1], radius)
    # Fork: public mirrors are often busy or slow; the last one tried may take ~20 s to answer.
    payload = osm_reco_provider.execute_overpass_query(query, timeout=30, max_mirrors=3)
    if payload.error:
        raise ServiceError(
            'OpenStreetMap could not be reached for recommendations. Please try again later.',
            code='upstream_error',
            status=503,
        )

    places = parse_overpass(payload.data or {}, origin, category_key)
    for place in places:
        place['sources'] = ['osm']
        place['quality_score'] = score_place(place, radius)
    places.sort(key=lambda p: p['quality_score'], reverse=True)
    results = places[:limit]

    return {
        'count': len(results),
        'category': category_key,
        'results': results,
        'sources_used': {'osm': len(places)},
        'warnings': warnings,
    }
