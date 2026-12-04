"""
What a user can send to OpenStreetMap from the app (fork, Phase 4), and the checks on it.

Kept deliberately small and manual: one element per save, a comment the user typed, a fixed set
of tags (never anything taken from the user's own notes, ratings or photos), and a fresh read of
the element right before an edit so nobody else's change is overwritten.
"""

import math
import re
import unicodedata
from typing import Any, Dict, List, Optional
from urllib.parse import urlsplit

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from rest_framework import status

from core.cache import build_cache_key, get_cached, set_cached
from core.exceptions import APIError
from core.osm_ids import parse_ref

from . import api

# Tags the edit form offers. An element keeps every other tag exactly as it is.
EDITABLE_KEYS = (
    'name', 'opening_hours', 'website', 'contact:website', 'phone', 'contact:phone',
    'email', 'contact:email', 'cuisine', 'wheelchair',
)
WHEELCHAIR_VALUES = ('yes', 'limited', 'no', 'designated')

# The kinds of place that can be added. One of these tags is required on a new place.
PLACE_TYPES = [
    ('amenity', 'restaurant', 'Restaurant'),
    ('amenity', 'cafe', 'Café'),
    ('amenity', 'bar', 'Bar'),
    ('amenity', 'pub', 'Pub'),
    ('amenity', 'fast_food', 'Fast food'),
    ('amenity', 'ice_cream', 'Ice cream'),
    ('tourism', 'museum', 'Museum'),
    ('tourism', 'gallery', 'Gallery'),
    ('tourism', 'attraction', 'Attraction'),
    ('tourism', 'viewpoint', 'Viewpoint'),
    ('tourism', 'artwork', 'Artwork'),
    ('tourism', 'hotel', 'Hotel'),
    ('tourism', 'hostel', 'Hostel'),
    ('tourism', 'guest_house', 'Guest house'),
    ('tourism', 'camp_site', 'Campsite'),
    ('tourism', 'picnic_site', 'Picnic site'),
    ('leisure', 'park', 'Park'),
    ('natural', 'peak', 'Peak'),
    ('natural', 'beach', 'Beach'),
    ('historic', 'monument', 'Monument'),
    ('historic', 'memorial', 'Memorial'),
    ('historic', 'castle', 'Castle'),
    ('historic', 'ruins', 'Ruins'),
    ('amenity', 'toilets', 'Toilets'),
    ('amenity', 'drinking_water', 'Drinking water'),
    ('shop', 'yes', 'Shop'),
]
PRIMARY_KEYS = ('amenity', 'shop', 'tourism', 'leisure', 'historic', 'natural', 'craft', 'office')

NEARBY_METERS = 75
_CHECK_SALT = 'osm-nearby-check'
_CHECK_MAX_AGE = 30 * 60
MAX_VALUE = 255
PHONE_RE = re.compile(r'^\+?[0-9][0-9 ()./-]{3,}$')
EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def _invalid(message: str, code: str = 'osm.invalid_tags') -> APIError:
    return APIError(message, code=code)


def _check_value(key: str, value: str) -> None:
    if len(value) > MAX_VALUE:
        raise _invalid(f'"{key}" is longer than {MAX_VALUE} characters.')
    if key in ('website', 'contact:website'):
        parts = urlsplit(value)
        if parts.scheme not in ('http', 'https') or not parts.hostname:
            raise _invalid('A website must start with http:// or https://.')
    elif key in ('phone', 'contact:phone'):
        for number in value.split(';'):
            if not PHONE_RE.match(number.strip()):
                raise _invalid('A phone number has digits, spaces and an optional leading +, like +33 1 23 45 67 89.')
    elif key in ('email', 'contact:email'):
        if not EMAIL_RE.match(value):
            raise _invalid('That email address does not look right.')
    elif key == 'wheelchair' and value not in WHEELCHAIR_VALUES:
        raise _invalid(f'Wheelchair access is one of: {", ".join(WHEELCHAIR_VALUES)}.')


def clean_changes(changes: Dict[str, Optional[str]]) -> Dict[str, Optional[str]]:
    """Checked tag changes: a value sets the tag, an empty value or None removes it."""
    cleaned: Dict[str, Optional[str]] = {}
    for key, value in changes.items():
        if key not in EDITABLE_KEYS:
            raise _invalid(f'"{key}" cannot be changed here.')
        value = ' '.join(str(value).split()) if value is not None else ''
        if value:
            _check_value(key, value)
        cleaned[key] = value or None
    return cleaned


def _comment(comment: str) -> str:
    comment = ' '.join((comment or '').split())
    if len(comment) < 3:
        raise APIError('Write a short comment saying what you changed and how you know.', code='osm.comment_required')
    return comment[:255]


def _survey_tags(verified_on_site: bool) -> Dict[str, str]:
    return {'source': 'survey'} if verified_on_site else {}


def read_element(osm_type: str, osm_id: int) -> Dict[str, Any]:
    ref = parse_ref(osm_type, osm_id)
    if ref is None:
        raise APIError('Not an OpenStreetMap element.', code='osm.invalid_element', status=status.HTTP_404_NOT_FOUND)
    return api.get_element(*ref)


def element_summary(element: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'type': element['type'],
        'id': element['id'],
        'version': element['version'],
        'tags': element.get('tags') or {},
        'lat': element.get('lat'),
        'lon': element.get('lon'),
        'url': f"{_web_url()}/{element['type']}/{element['id']}",
    }


def _web_url() -> str:
    return settings.OSM_URL


# What a place page shows from OSM, each with the key OSM also uses for it.
DETAIL_KEYS = {
    'opening_hours': ('opening_hours',),
    'website': ('website', 'contact:website'),
    'phone': ('phone', 'contact:phone'),
    'email': ('email', 'contact:email'),
}
_DETAILS_CACHE = 'osm-details'
DETAILS_TIMEOUT = 60 * 60


def place_details(osm_type: str, osm_id: int) -> Dict[str, Any]:
    """Hours, website, phone and email of an element, read from OSM at most once an hour."""
    cached = get_cached(_DETAILS_CACHE, osm_type, str(osm_id))
    if cached is not None:
        return cached
    tags = read_element(osm_type, osm_id)['tags']
    details = {
        field: next((tags[key] for key in keys if tags.get(key)), None)
        for field, keys in DETAIL_KEYS.items()
    }
    details.update(type=osm_type, id=osm_id, url=f'{_web_url()}/{osm_type}/{osm_id}')
    return set_cached(_DETAILS_CACHE, osm_type, str(osm_id), value=details, timeout=DETAILS_TIMEOUT)


def forget_details(osm_type: str, osm_id: int) -> None:
    cache.delete(build_cache_key(_DETAILS_CACHE, osm_type, str(osm_id)))


def edit_element(token: str, osm_type: str, osm_id: int, version: int, changes: Dict[str, Optional[str]],
                 comment: str, verified_on_site: bool) -> Dict[str, Any]:
    """Apply ``changes`` to the element the user saw at ``version``; refuse if it changed since."""
    changes = clean_changes(changes)
    comment = _comment(comment)
    element = read_element(osm_type, osm_id)
    if element['version'] != version:
        raise APIError(
            'Someone changed this place on OpenStreetMap meanwhile. Check the new values and try again.',
            code='osm.conflict', status=status.HTTP_409_CONFLICT, element=element_summary(element),
        )
    tags = dict(element['tags'])
    for key, value in changes.items():
        if value is None:
            tags.pop(key, None)
        else:
            tags[key] = value
    if tags == element['tags']:
        raise APIError('Nothing changed.', code='osm.no_changes')
    if not tags.get('name') and element['tags'].get('name'):
        raise _invalid('A place that has a name keeps one.')
    result = api.upload(token, comment, _survey_tags(verified_on_site), 'modify', element, tags)
    forget_details(osm_type, osm_id)
    return {**result, 'changeset_url': f"{_web_url()}/changeset/{result['changeset']}",
            'url': f"{_web_url()}/{osm_type}/{osm_id}"}


def create_note(token: str, lat: float, lon: float, text: str) -> Dict[str, Any]:
    text = (text or '').strip()
    if len(text) < 10:
        raise APIError('Describe the problem in a sentence or two.', code='osm.note_too_short')
    if len(text) > 2000:
        raise APIError('Keep the note under 2000 characters.', code='osm.note_too_long')
    note_id = api.create_note(token, lat, lon, text)
    return {'id': note_id, 'url': f'{_web_url()}/note/{note_id}'}


# ------------------------------------------------------------------ new places


def _distance_m(lat1, lon1, lat2, lon2) -> float:
    rad = math.radians
    x = rad(lon2 - lon1) * math.cos(rad((lat1 + lat2) / 2))
    return math.hypot(x, rad(lat2 - lat1)) * 6371000


def _fold(text: str) -> str:
    text = unicodedata.normalize('NFKD', text or '').encode('ascii', 'ignore').decode().lower()
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', text).split())


def _kind(tags: Dict[str, str]) -> Optional[str]:
    for key in PRIMARY_KEYS:
        if tags.get(key):
            return f'{key}={tags[key]}'
    return None


def nearby(user, lat: float, lon: float, name: str = '') -> Dict[str, Any]:
    """
    Places already on OpenStreetMap within ~75 m, best matches first, and a token that lets
    ``create_place`` add a new one at this spot (so the check cannot be skipped).
    """
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise APIError('Those coordinates are not on Earth.', code='osm.invalid_coordinates')
    dlat = NEARBY_METERS / 111320
    dlon = dlat / max(math.cos(math.radians(lat)), 0.01)
    bbox = f'{lon - dlon:.6f},{lat - dlat:.6f},{lon + dlon:.6f},{lat + dlat:.6f}'
    data = api.map_area(bbox)
    elements = data.get('elements') or []
    coords = {e['id']: (e['lat'], e['lon']) for e in elements if e.get('type') == 'node' and 'lat' in e}
    wanted = _fold(name)
    candidates: List[Dict[str, Any]] = []
    for element in elements:
        tags = element.get('tags') or {}
        kind = _kind(tags)
        if not (tags.get('name') or kind):
            continue
        if element['type'] == 'node':
            point = (element['lat'], element['lon'])
        elif element['type'] == 'way':
            points = [coords[ref] for ref in element.get('nodes') or [] if ref in coords]
            if not points:
                continue
            point = (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))
        else:
            continue
        distance = _distance_m(lat, lon, *point)
        if distance > NEARBY_METERS:
            continue
        folded = _fold(tags.get('name', ''))
        same_name = bool(wanted and folded and (wanted in folded or folded in wanted))
        candidates.append({
            'type': element['type'], 'id': element['id'], 'name': tags.get('name') or '',
            'kind': kind, 'distance': round(distance), 'same_name': same_name,
            'url': f"{_web_url()}/{element['type']}/{element['id']}",
        })
    candidates.sort(key=lambda c: (not c['same_name'], c['distance']))
    check = signing.dumps({'u': user.id, 'lat': round(lat, 5), 'lon': round(lon, 5)}, salt=_CHECK_SALT)
    return {'candidates': candidates[:15], 'check_token': check}


def create_place(token: str, user, lat: float, lon: float, place_type: str, tags: Dict[str, Optional[str]],
                 comment: str, verified_on_site: bool, check_token: str) -> Dict[str, Any]:
    """Add one new place (a node) after ``nearby`` was shown for this spot."""
    try:
        check = signing.loads(check_token or '', salt=_CHECK_SALT, max_age=_CHECK_MAX_AGE)
    except signing.BadSignature:
        check = None
    if not check or check.get('u') != user.id or (check.get('lat'), check.get('lon')) != (round(lat, 5), round(lon, 5)):
        raise APIError('Check for places already mapped here first.', code='osm.nearby_check_required')
    match = next((t for t in PLACE_TYPES if f'{t[0]}={t[1]}' == place_type), None)
    if match is None:
        raise _invalid('Pick what kind of place this is.')
    cleaned = {k: v for k, v in clean_changes(tags).items() if v}
    if not cleaned.get('name'):
        raise _invalid('A new place needs its name, as written on the sign.')
    comment = _comment(comment)
    node = {'type': 'node', 'id': -1, 'lat': round(lat, 7), 'lon': round(lon, 7)}
    result = api.upload(token, comment, _survey_tags(verified_on_site), 'create', node,
                        {match[0]: match[1], **cleaned})
    return {**result, 'type': 'node', 'changeset_url': f"{_web_url()}/changeset/{result['changeset']}",
            'url': f"{_web_url()}/node/{result['id']}"}
