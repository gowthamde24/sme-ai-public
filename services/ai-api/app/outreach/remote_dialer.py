"""The worker's speed-to-lead dialer (OUTREACH_DIALER=voicelink, 16 Dec 2026): it asks the API to START the call (app/outreach/dial_service.py) and returns at once. The worker holds no telephony secret and places nothing
itself, so the gate that decides is the API's, the same for every call. It never waits for a call and never writes an item's result: the call's row carries the contact and the item, and the database writes the result when
the row has ended (scheduler_outreach_collect, run at the start of every outreach pass). Any answer, any error and any timeout is `started`: after a request the API may already have placed the call, so nothing here may
make the item look failed or be dialled again (the API also refuses a second call for an item that has an unfinished or uncollected call). Counts only are logged."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.outreach.runner import DialResult

log = logging.getLogger("app.outreach.remote_dialer")


class RemoteDialer:
    name = "voicelink"

    def __init__(self, api_url: str, *, wait_s: float = 30.0, client: httpx.Client | None = None) -> None:
        self._url = api_url.rstrip("/") + "/v1/internal/outreach/dial"
        self._timeout = max(10.0, min(float(wait_s), 60.0))   # placing a call takes seconds (the gate, then the provider's request); the call itself is not waited for
        self._client = client or httpx.Client(timeout=self._timeout)
        self._token = ""

    def use_token(self, token: str) -> None:
        self._token = token

    def dial(self, call: dict[str, Any]) -> DialResult:
        keys = ("tenant_id", "item_id", "phone", "language", "lead_id", "contact_id", "owner_kind")
        body = {k: call.get(k) for k in keys if call.get(k) is not None}
        try:
            r = self._client.post(self._url, json=body, headers={"authorization": f"Bearer {self._token}"}, timeout=self._timeout)
        except httpx.HTTPError as exc:
            log.error("outreach dial: the API did not answer (%s): the call may be placed; nothing is redialled", exc.__class__.__name__)
            return DialResult("started")
        if r.status_code != 200:
            log.error("outreach dial: the API answered %s", r.status_code)
            return DialResult("started")
        try:
            word = str(r.json().get("result"))
        except ValueError:
            word = "unreadable"
        if word not in ("accepted", "refused", "already_called", "unknown"):
            log.error("outreach dial: the API's answer was not understood")
        return DialResult("started")
