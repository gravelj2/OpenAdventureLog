"""
Encrypts small secrets stored in the database, such as OpenStreetMap tokens (fork, Phase 4).

The key comes from ``OSM_TOKEN_KEY`` when set, else it is derived from ``SECRET_KEY``. Either way
it lives in the environment, not the database, so a database dump alone does not reveal tokens.
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _fernet() -> Fernet:
    secret = getattr(settings, 'OSM_TOKEN_KEY', '') or settings.SECRET_KEY
    key = hashlib.sha256(f'openadventurelog-secrets:{secret}'.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str | None:
    """The plain value, or None when it was encrypted with another key (or is not ours)."""
    try:
        return _fernet().decrypt(value.encode()).decode()
    except (InvalidToken, ValueError):
        return None
