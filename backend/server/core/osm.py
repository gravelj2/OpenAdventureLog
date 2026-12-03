"""
The OpenStreetMap services this server talks to, and the rules for talking to them.

One place for the endpoints (each can point at your own instance through the environment), the
User-Agent every OSM request sends, and the limit of one request per second to the public
Nominatim server for the whole app, as its usage policy requires:
https://operations.osmfoundation.org/policies/nominatim/
"""

import threading
import time
from typing import Dict, List, Optional
from urllib.parse import urlsplit

from django.conf import settings
from django.core.cache import cache

PUBLIC_NOMINATIM_HOST = 'nominatim.openstreetmap.org'
NOMINATIM_INTERVAL_SECONDS = 1.0
# How long a lookup waits for its turn before it gives up with a "busy" error.
NOMINATIM_MAX_WAIT_SECONDS = 5.0
_SLOT_KEY = 'osm:nominatim:slot'

_local_lock = threading.Lock()
_local_next_allowed = 0.0


def user_agent() -> str:
    return settings.OSM_USER_AGENT


def headers(language: Optional[str] = None) -> Dict[str, str]:
    result = {'User-Agent': user_agent()}
    if language:
        result['Accept-Language'] = language
    return result


def nominatim_url(path: str) -> str:
    """e.g. ``nominatim_url('search')`` -> ``https://nominatim.openstreetmap.org/search``."""
    return f"{settings.NOMINATIM_URL.rstrip('/')}/{path.lstrip('/')}"


def nominatim_host() -> str:
    return urlsplit(settings.NOMINATIM_URL).hostname or ''


def overpass_urls() -> List[str]:
    return list(settings.OVERPASS_URLS)


def _claim_shared_slot() -> bool:
    """One slot per second across every worker process, held in the shared cache."""
    try:
        if cache.add(_SLOT_KEY, 1, timeout=NOMINATIM_INTERVAL_SECONDS):
            return True
        # A cache that stores nothing (down, or the dummy backend) must not block every lookup;
        # the per-process limit below still applies then.
        return cache.get(_SLOT_KEY) is None
    except Exception:
        return True


def wait_for_nominatim(max_wait: float = NOMINATIM_MAX_WAIT_SECONDS) -> bool:
    """
    Wait for this server's turn to call Nominatim. False when no turn came within ``max_wait``.

    Only the public server is limited; your own instance (``NOMINATIM_URL``) sets its own rules.
    Call this right before the request, after the cache missed, so cached answers cost nothing.
    """
    global _local_next_allowed
    if nominatim_host() != PUBLIC_NOMINATIM_HOST or not getattr(settings, 'NOMINATIM_RATE_LIMIT', True):
        return True

    deadline = time.monotonic() + max_wait
    if not _local_lock.acquire(timeout=max_wait):
        return False
    try:
        delay = _local_next_allowed - time.monotonic()
        if delay > 0:
            if time.monotonic() + delay > deadline:
                return False
            time.sleep(delay)
        while not _claim_shared_slot():
            if time.monotonic() + 0.1 > deadline:
                return False
            time.sleep(0.1)
        _local_next_allowed = time.monotonic() + NOMINATIM_INTERVAL_SECONDS
        return True
    finally:
        _local_lock.release()


BUSY_MESSAGE = 'OpenStreetMap is busy. Please try again in a moment.'
