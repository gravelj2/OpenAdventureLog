from typing import Dict, List, Optional

import requests

from django.conf import settings

from core import osm
from core.results import ProviderResult
from core.cache import cached_provider

# OpenStreetMap's usage policies ask clients to cache. One setting covers every OSM lookup.
OSM_CACHE_TIMEOUT = getattr(settings, 'OSM_CACHE_TIMEOUT', 60 * 60 * 24)


# Names come back in the requested language, so the language is part of the key.
@cached_provider(
    'osm_search',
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
