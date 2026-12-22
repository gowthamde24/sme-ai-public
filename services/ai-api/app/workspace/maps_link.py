"""The shop's Google Maps link (22 Dec 2026): ONE rule, the same pattern as the database CHECK on workspace.profiles.maps_url (migration 20261231998680).

Accepted: https only, at most 500 characters, no space, no user:password@, no port, and only these places:
  maps.app.goo.gl/...  maps.google.com/...  goo.gl/maps...  www.google.com/maps...  google.com/maps...  g.co/kgs...
Also refused (review of #1693): Google's redirect path (/url, e.g. maps.google.com/url?q=...), any "/./" or "/../" step, and any percent-encoded letter, digit, '-', '.', '_', '~', '/', a backslash or '%' (a real link never needs one; they could hide the rest); the
path is decoded once and checked again. Everything else is refused. Pure: no I/O."""

from __future__ import annotations

import re
from urllib.parse import unquote

MAX_CHARS = 500
# keep this pattern byte for byte equal to the CHECK of migration 20261231998680 (a test compares them)
PATTERN = r"^https://(maps\.app\.goo\.gl|maps\.google\.com|(goo\.gl|(www\.)?google\.com)/maps|g\.co/kgs)([/?#][A-Za-z0-9._~:/?#@!$&'()*+,;=%-]*)?$"
_RULE = re.compile(PATTERN)
# and this one byte for byte equal to the CHECK's `!~*` (case-insensitive)
FORBIDDEN = r"(%(2[def5]|3[0-9]|4[1-9a-f]|5[0-9acf]|6[1-9a-f]|7[0-9ae])|/url|/\.\.?([/?#]|$))"
_BAD = re.compile(FORBIDDEN, re.IGNORECASE)


def is_maps_url(value: object) -> bool:
    """True when `value` is a Google Maps link the shop may save (and the assistant may share)."""
    if not isinstance(value, str) or len(value) > MAX_CHARS or _RULE.match(value) is None or _BAD.search(value):
        return False
    return _BAD.search(unquote(value)) is None   # the path as a browser would read it, decoded once
