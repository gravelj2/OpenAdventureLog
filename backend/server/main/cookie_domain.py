"""Fork: the parent domain Django's session and CSRF cookies are set on.

It must match the frontend's choice (src/lib/server/session-cookies.ts, which uses `psl`), and
it must come from a current public suffix list: browsers reject a cookie set on a public suffix
such as `ts.net`, so a stale list breaks CSRF on Tailscale names (`app.<tailnet>.ts.net`).
"""

from typing import Optional

from publicsuffixlist import PublicSuffixList

_PSL = PublicSuffixList()


def cookie_domain(hostname: Optional[str]) -> Optional[str]:
    """`.example.com` for `app.example.com`; None (host-only) for IPs, single labels and suffixes."""
    if not hostname:
        return None
    if hostname.replace('.', '').isdigit() or '.' not in hostname:
        return None
    registrable = _PSL.privatesuffix(hostname)
    return f'.{registrable}' if registrable else None
