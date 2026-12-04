from typing import Dict, List

import logging
import time

import requests

from django.conf import settings

from core import osm
from core.results import ProviderResult
from core.cache import cached_provider

logger = logging.getLogger(__name__)

# Primary and fallback Overpass endpoints, in order (settings.OVERPASS_URLS).
OVERPASS_URLS: List[str] = osm.overpass_urls()

# A mirror that just failed or timed out is skipped for this long, so one dead public
# instance does not add its full timeout to every search.
MIRROR_COOLDOWN_SECONDS = 120
CONNECT_TIMEOUT = 3
# Fork: a mirror that is not the last one tried may use only this much of the budget, so the
# next one still gets a turn. The last one gets whatever is left.
MIRROR_READ_SECONDS = 8

# OpenStreetMap's usage policies ask clients to cache. One setting covers every OSM lookup.
OSM_CACHE_TIMEOUT = getattr(settings, 'OSM_CACHE_TIMEOUT', 60 * 60 * 24)
_mirror_unavailable_until: Dict[str, float] = {}


def _mark_down(url: str) -> None:
    _mirror_unavailable_until[url] = time.monotonic() + MIRROR_COOLDOWN_SECONDS


# Fork: a mirror that answers "busy" (429/5xx) quickly is reachable, so it is not cooled down;
# it gets one more try after this pause, while the search still has time.
BUSY_RETRY_PAUSE_SECONDS = 2


def _post(url: str, query: str, remaining: float, read_timeout: float):
    """One request. Returns (data, outcome): outcome is 'ok', 'busy', 'down' or 'failed'."""
    headers = {
        "User-Agent": osm.user_agent(),
        "Accept": "application/json",
    }
    try:
        # Send the query as a form field named 'data' which Overpass accepts
        response = requests.post(
            url,
            data={"data": query},
            timeout=(min(CONNECT_TIMEOUT, remaining), read_timeout),
            headers=headers,
        )
    except requests.exceptions.RequestException as e:
        return str(e), 'down'
    if response.status_code == 429 or response.status_code >= 500:
        return f"{response.status_code} from {url}", 'busy'
    if response.status_code != 200:
        logger.warning(
            "Overpass server %s returned status %s: %s", url, response.status_code, response.text[:1024]
        )
        return f"{response.status_code} from {url}", 'failed'
    try:
        return response.json() or {}, 'ok'
    except ValueError:
        # Fork: a broken mirror answers 200 with an HTML error page; try the next one.
        logger.warning("Invalid JSON from Overpass server %s", url)
        return f"invalid JSON from {url}", 'down'


# An identical query (same area, same filters) gives the same places, empty answers included.
@cached_provider('overpass', lambda query, *a, **k: (query,), OSM_CACHE_TIMEOUT)
def execute_overpass_query(query: str, timeout: int = 12, max_mirrors: int = len(OVERPASS_URLS)) -> ProviderResult[Dict]:
    """Try up to ``max_mirrors`` healthy mirrors in order. ``timeout`` is the total time budget, not per mirror."""
    deadline = time.monotonic() + timeout
    now = time.monotonic()
    mirrors = [u for u in OVERPASS_URLS if _mirror_unavailable_until.get(u, 0.0) <= now][:max_mirrors]
    if not mirrors:
        return ProviderResult(error="OpenStreetMap query error")

    last_error = None
    for attempt in range(2):
        if attempt:
            if deadline - time.monotonic() <= BUSY_RETRY_PAUSE_SECONDS + 1:
                break
            time.sleep(BUSY_RETRY_PAUSE_SECONDS)
        busy = []
        for index, url in enumerate(mirrors):
            remaining = deadline - time.monotonic()
            if remaining <= 0.5:
                break
            # A mirror that is not the last one tried may use only part of the budget.
            read_timeout = remaining if index == len(mirrors) - 1 else min(MIRROR_READ_SECONDS, remaining)
            result, outcome = _post(url, query, remaining, read_timeout)
            if outcome == 'ok':
                _mirror_unavailable_until.pop(url, None)
                return ProviderResult(data=result)
            last_error = result
            if outcome == 'down':
                _mark_down(url)
            elif outcome == 'busy':
                busy.append(url)
        mirrors = busy
        if not mirrors:
            break

    if last_error:
        logger.warning("All Overpass mirrors were unavailable: %s", last_error)
    return ProviderResult(error="OpenStreetMap query error")
