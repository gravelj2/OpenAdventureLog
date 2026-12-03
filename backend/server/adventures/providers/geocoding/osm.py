from typing import Dict, Optional

import requests

from django.conf import settings

from core import osm
from core.results import ProviderResult
from core.cache import cached_provider, coordinate_key
from core.net import is_resolvable

# OpenStreetMap's usage policies ask clients to cache. One setting covers every OSM lookup.
OSM_CACHE_TIMEOUT = getattr(settings, 'OSM_CACHE_TIMEOUT', 60 * 60 * 24)


@cached_provider(
    'osm_reverse',
    # Names come back in the requested language, so the language is part of the key.
    lambda lat, lon, language=None, **k: (
        coordinate_key(lat, 5),
        coordinate_key(lon, 5),
        language or '',
    ),
    OSM_CACHE_TIMEOUT,
)
def reverse_geocode(
    lat: float,
    lon: float,
    language: Optional[str] = None,
) -> ProviderResult[Dict]:
    if not is_resolvable(osm.nominatim_host()):
        return ProviderResult(error="Unable to resolve OpenStreetMap service")

    params = {
        "format": "jsonv2",
        "addressdetails": 1,
        "namedetails": 1,
        "extratags": 1,
        "zoom": 18,
        "lat": lat,
        "lon": lon,
    }
    if not osm.wait_for_nominatim():
        return ProviderResult(error=osm.BUSY_MESSAGE)
    try:
        response = requests.get(
            osm.nominatim_url('reverse'), headers=osm.headers(language), params=params, timeout=(1, 5)
        )
        response.raise_for_status()
    except requests.exceptions.Timeout:
        return ProviderResult(error="Request timed out while contacting OpenStreetMap")
    except requests.exceptions.RequestException:
        return ProviderResult(error="OpenStreetMap service error")

    return ProviderResult(data=response.json() or {})
