"""
A small client for the OpenStreetMap editing API 0.6 (fork, Phase 4).

Reads use the ``.json`` forms; writes send OSM's XML. Every write goes through one changeset that
is closed again right away. Nothing here runs in the background: each call is one request a user
confirmed. https://wiki.openstreetmap.org/wiki/API_v0.6
"""

from typing import Any, Dict, Optional
from xml.etree.ElementTree import Element, SubElement, tostring

import defusedxml.ElementTree as SafeET
import requests
from django.conf import settings
from rest_framework import status

from core import osm
from core.exceptions import APIError

TIMEOUT = (5, 30)

_ERRORS = {
    401: ('osm.reconnect_required', 'OpenStreetMap no longer accepts this connection. Reconnect your account.'),
    403: ('osm.forbidden', 'OpenStreetMap refused this change for your account.'),
    404: ('osm.not_found', 'That OpenStreetMap element does not exist.'),
    409: ('osm.conflict', 'Someone changed this element on OpenStreetMap meanwhile.'),
    410: ('osm.gone', 'That element was deleted from OpenStreetMap.'),
    429: ('osm.rate_limited', 'OpenStreetMap asks to slow down. Try again in a little while.'),
}


def api_url(path: str) -> str:
    return f'{settings.OSM_API_URL}/api/0.6/{path.lstrip("/")}'


def _raise_for(response: requests.Response) -> None:
    code, message = _ERRORS.get(
        response.status_code, ('osm.upstream_error', 'OpenStreetMap answered with an error.')
    )
    raise APIError(
        message, code=code,
        status=status.HTTP_409_CONFLICT if response.status_code == 409 else (
            status.HTTP_502_BAD_GATEWAY if code == 'osm.upstream_error' else response.status_code
        ),
        osm_message=(response.text or '')[:300],
    )


def _request(method: str, path: str, token: Optional[str], **kwargs) -> requests.Response:
    headers = osm.headers()
    if token:
        headers['Authorization'] = f'Bearer {token}'
    if 'data' in kwargs and isinstance(kwargs['data'], bytes):
        headers['Content-Type'] = 'text/xml; charset=utf-8'
    try:
        response = requests.request(method, api_url(path), headers=headers, timeout=TIMEOUT, **kwargs)
    except requests.RequestException:
        raise APIError(
            'Could not reach OpenStreetMap.', code='osm.unreachable', status=status.HTTP_502_BAD_GATEWAY
        )
    if not response.ok:
        _raise_for(response)
    return response


def user_details(token: str) -> Dict[str, Any]:
    """``{'id': 123, 'display_name': 'name'}`` of the token's account."""
    try:
        return _request('GET', 'user/details.json', token).json()['user']
    except (ValueError, KeyError, TypeError):
        raise APIError(
            'OpenStreetMap sent an unexpected answer.', code='osm.upstream_error',
            status=status.HTTP_502_BAD_GATEWAY,
        )


def get_element(osm_type: str, osm_id: int) -> Dict[str, Any]:
    """The live element as OSM's JSON gives it (``type``, ``id``, ``version``, ``tags`` and its geometry refs)."""
    try:
        element = _request('GET', f'{osm_type}/{osm_id}.json', None).json()['elements'][0]
    except (ValueError, KeyError, IndexError, TypeError):
        raise APIError(
            'OpenStreetMap sent an unexpected answer.', code='osm.upstream_error',
            status=status.HTTP_502_BAD_GATEWAY,
        )
    element.setdefault('tags', {})
    return element


def map_area(bbox: str) -> Dict[str, Any]:
    """Everything mapped in a small box (``left,bottom,right,top``), live from the API."""
    try:
        return _request('GET', 'map.json', None, params={'bbox': bbox}).json()
    except ValueError:
        raise APIError(
            'OpenStreetMap sent an unexpected answer.', code='osm.upstream_error',
            status=status.HTTP_502_BAD_GATEWAY,
        )


def create_note(token: str, lat: float, lon: float, text: str) -> int:
    response = _request('POST', 'notes.json', token, data={'lat': lat, 'lon': lon, 'text': text})
    try:
        return int(response.json()['properties']['id'])
    except (ValueError, KeyError, TypeError):
        pass
    try:
        return int(SafeET.fromstring(response.content).find('.//id').text)
    except Exception:
        raise APIError(
            'OpenStreetMap saved the note but sent an unexpected answer.', code='osm.upstream_error',
            status=status.HTTP_502_BAD_GATEWAY,
        )


def _changeset_xml(tags: Dict[str, str]) -> bytes:
    root = Element('osm')
    changeset = SubElement(root, 'changeset')
    for key, value in tags.items():
        SubElement(changeset, 'tag', k=key, v=value)
    return tostring(root, encoding='utf-8')


def _element_xml(parent: Element, element: Dict[str, Any], changeset_id: int, tags: Dict[str, str]) -> None:
    attrs = {'id': str(element['id']), 'changeset': str(changeset_id)}
    if element.get('version') is not None:
        attrs['version'] = str(element['version'])
    if element['type'] == 'node':
        attrs['lat'] = str(element['lat'])
        attrs['lon'] = str(element['lon'])
    node = SubElement(parent, element['type'], **attrs)
    # A way keeps its nodes and a relation its members: an upload replaces the whole element.
    for ref in element.get('nodes') or []:
        SubElement(node, 'nd', ref=str(ref))
    for member in element.get('members') or []:
        SubElement(node, 'member', type=member['type'], ref=str(member['ref']), role=member.get('role') or '')
    for key, value in sorted(tags.items()):
        SubElement(node, 'tag', k=key, v=value)


def upload(token: str, comment: str, extra_changeset_tags: Dict[str, str], action: str,
           element: Dict[str, Any], tags: Dict[str, str]) -> Dict[str, int]:
    """
    One element in one changeset: ``action`` is ``create`` or ``modify``. Returns
    ``{'changeset': id, 'id': element id, 'version': new version}``. The changeset is closed even
    when the upload fails.
    """
    changeset_tags = {'created_by': osm.user_agent().split(' ')[0], 'comment': comment, **extra_changeset_tags}
    changeset_id = int(_request('PUT', 'changeset/create', token, data=_changeset_xml(changeset_tags)).text.strip())
    try:
        root = Element('osmChange', version='0.6', generator=changeset_tags['created_by'])
        _element_xml(SubElement(root, action), element, changeset_id, tags)
        response = _request(
            'POST', f'changeset/{changeset_id}/upload', token, data=tostring(root, encoding='utf-8')
        )
        try:
            result = SafeET.fromstring(response.content).find(element['type'])
            return {
                'changeset': changeset_id,
                'id': int(result.get('new_id')),
                'version': int(result.get('new_version')),
            }
        except Exception:
            raise APIError(
                'OpenStreetMap saved the change but sent an unexpected answer.', code='osm.upstream_error',
                status=status.HTTP_502_BAD_GATEWAY, changeset=changeset_id,
            )
    finally:
        try:
            requests.put(
                api_url(f'changeset/{changeset_id}/close'),
                headers={**osm.headers(), 'Authorization': f'Bearer {token}'}, timeout=TIMEOUT,
            )
        except requests.RequestException:
            pass  # OSM closes an idle changeset after an hour anyway.
