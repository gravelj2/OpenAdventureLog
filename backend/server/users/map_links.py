"""Validation for the per-account "open in map app" link template (fork)."""

import re

from rest_framework import serializers

PLACEHOLDERS = ('{lat}', '{lon}')
# A link scheme such as "geo:", "om:" or "https:". Anything else is not a link.
SCHEME_RE = re.compile(r'^([a-z][a-z0-9+.-]*):', re.IGNORECASE)
# Schemes that run code or embed content in the page instead of opening an app.
BLOCKED_SCHEMES = {'javascript', 'data', 'vbscript', 'file', 'blob', 'about'}


def clean_map_link_template(value):
    """
    The template stored for an account, or None for the default. It must start with a link
    scheme (an app's own, or https), use {lat} and {lon}, and contain no whitespace.
    """
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    match = SCHEME_RE.match(value)
    if not match:
        raise serializers.ValidationError('Start with a link scheme, such as https:// or geo:.')
    if match.group(1).lower() in BLOCKED_SCHEMES:
        raise serializers.ValidationError('This kind of link cannot open a map app.')
    if any(ch.isspace() for ch in value):
        raise serializers.ValidationError('A link cannot contain spaces.')
    missing = [p for p in PLACEHOLDERS if p not in value]
    if missing:
        raise serializers.ValidationError(f'The link must contain {" and ".join(missing)}.')
    return value
