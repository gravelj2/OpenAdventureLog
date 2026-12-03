from typing import Dict, List, Optional

import requests

from django.conf import settings

from core import osm
from core.results import ProviderResult
from core.cache import cached_provider

# OpenStreetMap's usage policies ask clients to cache. One setting covers every OSM lookup.
OSM_CACHE_TIMEOUT = getattr(settings, 'OSM_CACHE_TIMEOUT', 60 * 60 * 24)


# Names come back in the requested language, so the language is part of the key. v2: the answers
# carry extratags and address details, which older cached entries lack.
@cached_provider(
    'osm_search_v2',
    lambda query, limit=20, language=None, **k: (query, limit, language or ''),
    OSM_CACHE_TIMEOUT,
)
def search_places(
    query: str,
    limit: int = 20,
    language: Optional[str] = None,
) -> ProviderResult[List[Dict]]:
    params = {
        "q": query,
        "format": "jsonv2",
        "limit": limit,
        "addressdetails": 1,
        "extratags": 1,
    }

    if not osm.wait_for_nominatim():
        return ProviderResult(error=osm.BUSY_MESSAGE)
    try:
        response = requests.get(
            osm.nominatim_url('search'), headers=osm.headers(language), params=params, timeout=(2, 5)
        )
        response.raise_for_status()
    except requests.exceptions.Timeout:
        return ProviderResult(error="Request timed out while contacting OpenStreetMap")
    except requests.exceptions.RequestException:
        return ProviderResult(error="OpenStreetMap service error")

    try:
        data = response.json()
    except ValueError:
        # Nominatim answers blocks and rate limits with an HTML page, not JSON.
        return ProviderResult(error="OpenStreetMap returned an unreadable response")
    return ProviderResult(data=data or [])


@cached_provider(
    'osm_lookup',
    lambda osm_ids, language=None, **k: (osm_ids, language or ''),
    OSM_CACHE_TIMEOUT,
)
def lookup_places(osm_ids: str, language: Optional[str] = None) -> ProviderResult[List[Dict]]:
    """Places by OSM id, e.g. ``N123,W456`` (node, way, relation), with their tags."""
    params = {
        "osm_ids": osm_ids,
        "format": "jsonv2",
        "addressdetails": 1,
        "extratags": 1,
        "namedetails": 1,
    }

    if not osm.wait_for_nominatim():
        return ProviderResult(error=osm.BUSY_MESSAGE)
    try:
        response = requests.get(
            osm.nominatim_url('lookup'), headers=osm.headers(language), params=params, timeout=(2, 5)
        )
        response.raise_for_status()
        data = response.json()
    except requests.exceptions.Timeout:
        return ProviderResult(error="Request timed out while contacting OpenStreetMap")
    except (requests.exceptions.RequestException, ValueError):
        return ProviderResult(error="OpenStreetMap service error")
    return ProviderResult(data=data if isinstance(data, list) else [])
