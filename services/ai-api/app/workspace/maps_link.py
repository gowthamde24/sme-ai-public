"""The shop's Google Maps link (22 Dec 2026): ONE rule, the same pattern as the database CHECK on workspace.profiles.maps_url (migration 20261231998680).

Accepted: https only, at most 500 characters, no space, no user:password@, no port, and only these places:
  maps.app.goo.gl/...  maps.google.com/...  goo.gl/maps...  www.google.com/maps...  google.com/maps...  g.co/kgs...
Everything else is refused. Pure: no I/O."""

from __future__ import annotations

import re

MAX_CHARS = 500
# keep this pattern byte for byte equal to the CHECK of migration 20261231998680 (a test compares them)
PATTERN = r"^https://(maps\.app\.goo\.gl|maps\.google\.com|(goo\.gl|(www\.)?google\.com)/maps|g\.co/kgs)([/?#][A-Za-z0-9._~:/?#@!$&'()*+,;=%-]*)?$"
_RULE = re.compile(PATTERN)


def is_maps_url(value: object) -> bool:
    """True when `value` is a Google Maps link the shop may save (and the assistant may share)."""
    return isinstance(value, str) and len(value) <= MAX_CHARS and _RULE.match(value) is not None
