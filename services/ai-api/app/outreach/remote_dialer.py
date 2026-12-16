"""The worker's speed-to-lead dialer (OUTREACH_DIALER=voicelink, 16 Dec 2026): it asks the API to place the call (app/outreach/dial_service.py) and turns the answer into a `DialResult`. The worker holds no telephony
secret and places nothing itself, so the gate that decides is the API's, the same for every call. Any failure (no answer from the API, an error, a refusal) is `failed`: the database counts the attempt and its own
limits stop a retry storm. Counts only are logged."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.outreach.runner import DialResult

log = logging.getLogger("app.outreach.remote_dialer")


class RemoteDialer:
    name = "voicelink"

    def __init__(self, api_url: str, *, wait_s: float = 100.0, client: httpx.Client | None = None) -> None:
        self._url = api_url.rstrip("/") + "/v1/internal/outreach/dial"
        self._timeout = wait_s + 40.0   # the API blocks for the length of the call
        self._client = client or httpx.Client(timeout=self._timeout)
        self._token = ""

    def use_token(self, token: str) -> None:
        self._token = token

    def dial(self, call: dict[str, Any]) -> DialResult:
        keys = ("tenant_id", "item_id", "phone", "language", "lead_id", "owner_kind")
        body = {k: call.get(k) for k in keys if call.get(k) is not None}
        try:
            r = self._client.post(self._url, json=body, headers={"authorization": f"Bearer {self._token}"}, timeout=self._timeout)
        except httpx.HTTPError as exc:
            log.error("outreach dial: the API did not answer (%s)", exc.__class__.__name__)
            return DialResult("failed")
        if r.status_code != 200:
            log.error("outreach dial: the API answered %s", r.status_code)
            return DialResult("failed")
        try:
            data = r.json()
            result = str(data["result"])
            if result not in ("no_answer", "busy", "voicemail", "connected", "failed"):
                raise ValueError
            return DialResult(result, float(data.get("minutes") or 0.0), data.get("outcome") if isinstance(data.get("outcome"), dict) else None, bool(data.get("stop")))
        except (ValueError, KeyError, TypeError):
            log.error("outreach dial: the API's answer was not understood")
            return DialResult("failed")
