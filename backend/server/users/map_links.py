"""Validation for the per-account "open in map app" links (fork)."""

import re

from rest_framework import serializers

PLACEHOLDERS = ('{lat}', '{lon}')
# A link scheme such as "geo:", "om:" or "https:". Anything else is not a link.
SCHEME_RE = re.compile(r'^([a-z][a-z0-9+.-]*):', re.IGNORECASE)
# Schemes that run code or embed content in the page instead of opening an app.
BLOCKED_SCHEMES = {'javascript', 'data', 'vbscript', 'file', 'blob', 'about'}


MAX_LINKS = 4


def _clean_one(value):
    match = SCHEME_RE.match(value)
    if not match:
        raise serializers.ValidationError('Start with a link scheme, such as https:// or geo:.')
    if match.group(1).lower() in BLOCKED_SCHEMES:
        raise serializers.ValidationError('This kind of link cannot open a map app.')
    missing = [p for p in PLACEHOLDERS if p not in value]
    if missing:
        raise serializers.ValidationError(f'The link must contain {" and ".join(missing)}.')
    return value


def clean_map_link_template(value):
    """
    The templates stored for an account, or None for the default. Up to four, separated by
    spaces (a link has none), one per map app the place page offers. Each must start with a
    link scheme (an app's own, or https) and use {lat} and {lon}.
    """
    if value is None:
        return None
    links = value.split()
    if not links:
        return None
    if len(links) > MAX_LINKS:
        raise serializers.ValidationError(f'Pick at most {MAX_LINKS} map apps.')
    cleaned = []
    for link in links:
        link = _clean_one(link)
        if link not in cleaned:
            cleaned.append(link)
    return ' '.join(cleaned)
