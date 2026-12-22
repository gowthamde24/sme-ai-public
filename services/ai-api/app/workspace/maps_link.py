"""The shop's Google Maps link (22 Dec 2026): ONE rule, the same patterns as the database CHECK on workspace.profiles.maps_url (migration 20261231998680).

Accepted: https only, at most 500 characters, no space, no user:password@, no port, and only these places:
  maps.app.goo.gl/...  maps.google.com/...  goo.gl/maps...  www.google.com/maps...  google.com/maps...  g.co/kgs...
A place link's own data is accepted as Google writes it: %2F inside the data ("!16s%2Fg%2F..."), encoded spaces, commas and plus signs, and letters of any language, raw or percent-encoded.
Refused besides (review of #1693): a path that STARTS with Google's redirect (/url, also spelled with encoded letters), any "/./" or "/../" step (also as %2e / %2f), an encoded percent (%25: double
encoding), the invisible characters every text column refuses (app.text_is_clean), raw or percent-encoded (controls, U+00AD, U+200B-U+200F, U+2028-U+202E, U+2060-U+2069, U+FEFF, tags), and
upper case in the host (the web lowercases the scheme and host before sending). The shared examples are packages/contracts/maps_url_examples.json (the web reads the same file). Pure: no I/O."""

from __future__ import annotations

import re

MAX_CHARS = 500
# keep these two patterns byte for byte equal to the CHECK of migration 20261231998680 (a test compares them; pgTAP runs every shared example against the CHECK)
PATTERN = r"^https://(maps\.app\.goo\.gl|maps\.google\.com|(goo\.gl|(www\.)?google\.com)/maps|g\.co/kgs)([/?#][A-Za-z0-9._~:/?#@!$&'()*+,;=%\u00a0-\ufffd-]*)?$"
FORBIDDEN = r"(^https://[^/?#]+/(u|%75)(r|%72)(l|%6c)([/?#]|$)|(/|%2f)(\.|%2e){1,2}(/|%2f|[?#]|$)|%25|%(0[0-9a-f]|1[0-9a-f]|7f)|%c2%([89][0-9a-f]|ad)|%e2%80%(8[b-f]|a[89a-e])|%e2%81%a[0-46-9]|%ef%bb%bf|%f3%a0%8[01]%)"   # the CHECK uses it with `!~*` (case-insensitive)
_RULE = re.compile(PATTERN)
_BAD = re.compile(FORBIDDEN, re.IGNORECASE)
# the characters app.text_is_clean refuses (migration 20261006100000), so the API refuses exactly what the table refuses
_UNCLEAN = re.compile("[\u0001-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\u200b\u2028\u2029\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]")


def is_maps_url(value: object) -> bool:
    """True when `value` is a Google Maps link the shop may save (and the assistant may share)."""
    return (isinstance(value, str) and len(value) <= MAX_CHARS and _RULE.fullmatch(value) is not None and _BAD.search(value) is None
            and _UNCLEAN.search(value) is None)
