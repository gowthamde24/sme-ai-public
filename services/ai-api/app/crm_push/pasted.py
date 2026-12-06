"""A business pastes the ADDRESS of its page in the other tool instead of typing a name or an id from it (connectors v2, 5 Dec 2026: "make the connectors as simple as possible").
Everything here is pure text work: nothing is fetched, and what cannot be read is returned as typed (the adapter's own check then says `config`)."""

# ruff: noqa: E501

from __future__ import annotations

import re
from urllib.parse import urlsplit


def host_of(text: str) -> str | None:
    """The host of a pasted address: `https://x.example.com/a?b` -> x.example.com; a bare host stays; anything with a space, an `@` or no dot-free chance is None."""
    raw = text.strip()
    if not raw or re.search(r"[\s@]", raw) or len(raw) > 300:
        return None
    candidate = raw if "://" in raw else "https://" + raw
    try:
        host = urlsplit(candidate).hostname
    except ValueError:
        return None
    return host.lower().rstrip(".") if host else None


def first_label_under(text: str, suffix: str) -> str | None:
    """`mycompany.pipedrive.com` or a pasted page of it -> `mycompany`; a bare `mycompany` stays; another host is None."""
    host = host_of(text)
    if host is None:
        return None
    if host.endswith("." + suffix):
        label = host[: -(len(suffix) + 1)]
        return label if label and "." not in label else None
    return host if "." not in host else None


def airtable_base_id(text: str) -> str | None:
    """`https://airtable.com/appXXXXXXXXXXXXXX/tblYYYYYYYYYYYYYY/viw...?blocks=hide` -> `appXXXXXXXXXXXXXX`."""
    m = re.search(r"(?:^|/)(app[A-Za-z0-9]{10,20})(?:[/?#]|$)", text.strip())
    return m.group(1) if m else None


def notion_database_id(text: str) -> str | None:
    """A Notion page address ends in the 32-character id (before `?v=`), with or without hyphens, after the page's title words."""
    path = text.strip().split("?")[0].split("#")[0]   # the id is the last thing before the query, or the whole text when only the id was pasted
    m = re.search(r"([0-9a-fA-F]{32}|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})/?$", path)
    return m.group(1).lower() if m else None
