"""
Connecting a user's OpenStreetMap account (fork, Phase 4): OAuth 2 with PKCE.

The operator registers one OAuth 2 app on openstreetmap.org (or the sandbox) whose redirect URI is
this site's ``/settings/integrations/osm/callback`` page, and sets ``OSM_OAUTH_CLIENT_ID``.
"""

import base64
import hashlib
import secrets
from urllib.parse import urlencode

import requests
from django.conf import settings
from rest_framework import status

from core import osm
from core.crypto import encrypt
from core.exceptions import APIError
from integrations.models import OsmConnection

from .api import user_details

SCOPES = 'read_prefs write_api write_notes'
_SESSION_KEY = 'osm_oauth'


def configured() -> bool:
    return bool(settings.OSM_OAUTH_CLIENT_ID)


def redirect_uri() -> str:
    return settings.OSM_OAUTH_REDIRECT_URI or f'{settings.FRONTEND_URL.rstrip("/")}/settings/integrations/osm/callback'


def require_configured():
    if not configured():
        raise APIError(
            'OpenStreetMap is not set up on this server.', code='osm.not_configured',
            status=status.HTTP_404_NOT_FOUND,
        )


def start_authorization(request) -> str:
    """The openstreetmap.org address that asks the user to allow this app. State lives in the session."""
    require_configured()
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    request.session[_SESSION_KEY] = {'state': state, 'verifier': verifier}
    query = urlencode({
        'response_type': 'code',
        'client_id': settings.OSM_OAUTH_CLIENT_ID,
        'redirect_uri': redirect_uri(),
        'scope': SCOPES,
        'state': state,
        'code_challenge': challenge,
        'code_challenge_method': 'S256',
    })
    return f'{settings.OSM_URL}/oauth2/authorize?{query}'


def finish_authorization(request, code: str, state: str) -> OsmConnection:
    """Trade the code OSM sent back for a token and save the connection. The state is single-use."""
    require_configured()
    pending = request.session.pop(_SESSION_KEY, None)
    if not pending or not secrets.compare_digest(str(pending.get('state', '')), state or ''):
        raise APIError(
            'This sign-in link expired or was not started here. Try connecting again.',
            code='osm.invalid_state',
        )
    data = {
        'grant_type': 'authorization_code',
        'code': code,
        'redirect_uri': redirect_uri(),
        'client_id': settings.OSM_OAUTH_CLIENT_ID,
        'code_verifier': pending['verifier'],
    }
    if settings.OSM_OAUTH_CLIENT_SECRET:
        data['client_secret'] = settings.OSM_OAUTH_CLIENT_SECRET
    try:
        response = requests.post(
            f'{settings.OSM_URL}/oauth2/token', data=data, headers=osm.headers(), timeout=(5, 20)
        )
        payload = response.json() if response.ok else {}
    except (requests.RequestException, ValueError):
        payload = {}
    token = payload.get('access_token')
    if not token:
        raise APIError(
            'OpenStreetMap did not accept the sign-in. Try connecting again.',
            code='osm.authorization_failed', status=status.HTTP_502_BAD_GATEWAY,
        )
    details = user_details(token)
    connection, _ = OsmConnection.objects.update_or_create(
        user=request.user,
        defaults={
            'osm_user_id': details['id'],
            'display_name': details.get('display_name') or '',
            'access_token': encrypt(token),
            'scope': payload.get('scope') or SCOPES,
            'api_url': settings.OSM_API_URL,
        },
    )
    return connection


def disconnect(connection: OsmConnection) -> None:
    """Forget the token, and ask OSM to revoke it too (best effort)."""
    token = connection.token
    connection.delete()
    if not token or not configured():
        return
    data = {'token': token, 'client_id': settings.OSM_OAUTH_CLIENT_ID}
    if settings.OSM_OAUTH_CLIENT_SECRET:
        data['client_secret'] = settings.OSM_OAUTH_CLIENT_SECRET
    try:
        requests.post(f'{settings.OSM_URL}/oauth2/revoke', data=data, headers=osm.headers(), timeout=(5, 10))
    except requests.RequestException:
        pass


def connection_for(user) -> OsmConnection:
    """The user's working connection, or an error that tells them to (re)connect."""
    require_configured()
    connection = OsmConnection.objects.filter(user=user).first()
    if connection is None:
        raise APIError(
            'Connect your OpenStreetMap account first.', code='osm.not_connected',
            status=status.HTTP_404_NOT_FOUND,
        )
    if connection.api_url != settings.OSM_API_URL or connection.token is None:
        raise APIError(
            'Reconnect your OpenStreetMap account.', code='osm.reconnect_required',
            status=status.HTTP_409_CONFLICT,
        )
    return connection
