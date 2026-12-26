"""The worker's side of "Call people" (21 Dec 2026): once a pass it asks the API to go one step further with the approved call lists (POST /v1/internal/tasks/calls). The worker holds no telephony secret and decides nothing.
It runs only where the worker already asks the API to place calls (OUTREACH_DIALER=voicelink with a checked OUTREACH_API_URL); the API answers 404 while TASKS_DIALER is empty, and then nothing happens. A call takes a moment
to start and nobody waits for its end; an error or a timeout is only logged: who was called is in the database, and nothing is dialled twice."""

from __future__ import annotations

import logging

import httpx

log = logging.getLogger("app.tasks.worker_calls")


class TaskCallsPass:
    PATH = "/v1/internal/tasks/calls"
    NAME = "task calls"

    def __init__(self, api_url: str, *, limit: int = 5, wait_s: float = 60.0, client: httpx.Client | None = None) -> None:
        self._url = api_url.rstrip("/") + self.PATH
        self._limit = max(1, min(int(limit), 5))
        self._client = client or httpx.Client(timeout=wait_s)

    def run(self, token: str) -> dict[str, int] | None:
        """The API's counts; None when the lists are off there or the API could not be asked."""
        try:
            r = self._client.post(self._url, json={"limit": self._limit}, headers={"authorization": f"Bearer {token}"})
        except httpx.HTTPError as exc:
            log.error("%s: the API did not answer (%s)", self.NAME, exc.__class__.__name__)
            return None
        if r.status_code == 404:
            return None   # TASKS_DIALER is empty there: nothing to do
        if r.status_code != 200:
            log.error("%s: the API answered %s", self.NAME, r.status_code)
            return None
        body = r.json()
        return {k: int(v) for k, v in body.items()} if isinstance(body, dict) else None


class ReturnCallsPass(TaskCallsPass):
    """HUNG_UP_AUTO_CALL (25 Dec 2026): the same request for the people who hung up (app/telephony/return_calls.py). The API answers 404 while it is off there."""

    PATH = "/v1/internal/telephony/return-calls"
    NAME = "return calls"
