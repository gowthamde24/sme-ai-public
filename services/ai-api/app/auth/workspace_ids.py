"""Every record a request names must belong to the workspace in its address (7 Dec 2026, release blocker).

A person may belong to several workspaces; row security then shows them all, and some database functions act on whichever workspace owns the record. So for every `/v1/tenants/{B}/...` request the shared
role check collects every record id the request carries (path, query, JSON body at any depth, form fields) and asks the database whether one of them is a record of ANOTHER workspace of this person
(`ids_outside_workspace`, migration 20261231997877). If so the answer is the same 404 as for an unknown id. It FAILS CLOSED: if the question cannot be answered, the request is refused."""

from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Any
from urllib.parse import unquote_plus

from fastapi import Request

from app.errors import ApiError, not_found

logger = logging.getLogger("app.auth")

# dashed or bare 32 hex digits, standing alone (never a slice of a longer hash)
_ID = re.compile(r"(?<![0-9A-Za-z])(?:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}|[0-9a-fA-F]{32})(?![0-9A-Za-z])")
BATCH = 1000
_FORMS = ("multipart/form-data", "application/x-www-form-urlencoded")


def collect(value: Any, into: set[uuid.UUID]) -> None:
    """Every id inside a decoded value: strings (a list typed as one string, JSON kept in a form field), and the keys and values of objects and arrays at any depth."""
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            into.update(uuid.UUID(found) for found in _ID.findall(item))
        elif isinstance(item, dict):
            stack.extend(item.keys())
            stack.extend(item.values())
        elif isinstance(item, list | tuple):
            stack.extend(item)


async def request_record_ids(request: Request) -> list[uuid.UUID]:
    """The record ids one request carries (never the workspace id of the address itself)."""
    found: set[uuid.UUID] = set()
    collect([v for k, v in request.path_params.items() if k != "tenant_id"], found)
    collect([v for _, v in request.query_params.multi_items()], found)
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if kind in _FORMS:   # read as text (no form parser is installed): an id is plain characters in either form encoding
            text = (await request.body()).decode("utf-8", errors="replace")
            boundary = request.headers.get("content-type", "").partition("boundary=")[2].strip().strip('"')   # the part separator is random hex, not an id
            collect(unquote_plus(text) if kind == "application/x-www-form-urlencoded" else text.replace(boundary, " ") if boundary else text, found)
        elif not kind or kind.endswith("json"):
            raw = await request.body()   # cached: the route reads the same bytes
            if raw:
                try:
                    collect(json.loads(raw), found)
                except (ValueError, RecursionError):
                    collect(raw.decode("utf-8", errors="replace"), found)   # not JSON after all: look at it as text
    try:
        found.discard(uuid.UUID(str(request.path_params.get("tenant_id", ""))))
    except ValueError:
        pass
    return sorted(found)


def ensure_in_workspace(repository: Any, token: str, tenant_id: uuid.UUID, ids: list[uuid.UUID]) -> None:
    """404 when one of the ids belongs to another workspace of the caller; refused (never passed) when the database does not give a clear answer."""
    for start in range(0, len(ids), BATCH):
        outside = repository.ids_outside_workspace(token, tenant_id, ids[start : start + BATCH])   # an error or a time-out raises: the request ends here
        if outside is True:
            raise not_found()
        if outside is not False:
            logger.error("workspace check gave no clear answer")
            raise ApiError(503, "unavailable", "That cannot be checked right now. Try again in a moment.")
