"""OpenStreetMap element ids: ``node``/``way``/``relation`` plus a number, or the short form ``N123``."""

import re
from typing import Any, Optional, Tuple

OSM_TYPES = ('node', 'way', 'relation')
OSM_TYPE_CHOICES = [('node', 'Node'), ('way', 'Way'), ('relation', 'Relation')]
SHORT_ID_RE = re.compile(r'^([NWR])([1-9][0-9]{0,18})$')
_PREFIX = {'node': 'N', 'way': 'W', 'relation': 'R'}
_TYPE = {prefix: osm_type for osm_type, prefix in _PREFIX.items()}
MAX_ID = 2 ** 63 - 1


def short_id(osm_type: Any, osm_id: Any) -> Optional[str]:
    """``('way', 123)`` -> ``'W123'``; None when either part is unusable."""
    parsed = parse_ref(osm_type, osm_id)
    return f'{_PREFIX[parsed[0]]}{parsed[1]}' if parsed else None


def parse_short_id(value: Any) -> Optional[Tuple[str, int]]:
    """``'W123'`` -> ``('way', 123)``; None for anything else."""
    match = SHORT_ID_RE.match(str(value or '').strip())
    if not match:
        return None
    return parse_ref(_TYPE[match.group(1)], match.group(2))


def parse_ref(osm_type: Any, osm_id: Any) -> Optional[Tuple[str, int]]:
    """A checked ``(type, id)`` pair, or None."""
    kind = str(osm_type or '').strip().lower()
    if kind not in OSM_TYPES:
        return None
    try:
        number = int(osm_id)
    except (TypeError, ValueError):
        return None
    # The database column is a signed 64-bit integer.
    if number <= 0 or number > MAX_ID:
        return None
    return kind, number
