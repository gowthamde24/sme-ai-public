"""Wiring of speed to lead (job DR A3): the API's service and the worker's runner."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlsplit

from app.config import ConfigurationError, Settings
from app.outreach.repository import PostgrestOutreachRepository
from app.outreach.runner import RUN_LIMIT, Dialer, FakeDialer, OutreachRunner
from app.outreach.service import OutreachService

logger = logging.getLogger("app.outreach.wiring")


def build_outreach(rest_url: str, anon_key: str) -> OutreachService:
    return OutreachService(PostgrestOutreachRepository(rest_url, anon_key))


def _api_url_ok(url: str, public_base_url: str | None) -> bool:
    """The worker sends the scheduler's bearer token to this address, so it must be https and the API's own host (PUBLIC_BASE_URL, which the worker also carries): anything else, or no PUBLIC_BASE_URL to compare with, is refused."""
    try:
        mine, theirs = urlsplit(url), urlsplit((public_base_url or "").strip())
    except ValueError:
        return False
    return mine.scheme == "https" and bool(mine.hostname) and mine.username is None and mine.password is None and theirs.scheme == "https" and mine.hostname == theirs.hostname


def build_dialer(settings: Settings) -> Dialer | None:
    """Empty = no dialer (calls wait in the queue). `fake` = the table-driven fake (an explicit choice; staging and development). There is no real telephony yet."""
    choice = settings.outreach_dialer.strip().lower()
    if choice == "":
        return None
    if choice == "fake":
        if settings.api_env == "production" and settings.outreach_test_dialer.strip().lower() != "allowed":
            # not a refusal to start: that would stop every other job of the worker. No dialer: the calls wait, and nothing is made up.
            logger.error("outreach: the test dialer is not allowed here; calls wait")
            return None
        return FakeDialer()   # explicit opt-in: only deploy/staging.sh sets it; it dials nobody and answers by a table
    if choice in ("voicelink", "plivo"):
        # the real dialer (16 Dec 2026): the worker asks the API to place each call; the gate is the API's. A missing address is not a refusal to start (that would stop every other job): no dialer, the calls wait.
        url = settings.outreach_api_url.strip()
        if not _api_url_ok(url, settings.public_base_url):
            logger.error("outreach: OUTREACH_DIALER=%s needs OUTREACH_API_URL (https, the same host as PUBLIC_BASE_URL); calls wait", choice)
            return None
        from app.outreach.remote_dialer import RemoteDialer

        return RemoteDialer(url)
    raise ConfigurationError("OUTREACH_DIALER must be empty, 'fake' or 'voicelink'")


def build_outreach_runner(settings: Settings, rest_url: str, anon_key: str) -> OutreachRunner:
    from app.outreach.remote_dialer import RemoteDialer

    dialer = build_dialer(settings)
    # the real dialer only STARTS each call (the API answers at once), but a pass should not start a burst: a few items per pass; the fake one keeps the whole batch
    limit = max(1, int(settings.outreach_calls_per_run)) if isinstance(dialer, RemoteDialer) else RUN_LIMIT
    return OutreachRunner(PostgrestOutreachRepository(rest_url, anon_key), dialer, run_limit=limit)


def build_return_calls_pass(settings: Settings) -> Any:
    """HUNG_UP_AUTO_CALL: the worker's request for the people who hung up, over the same checked address. None unless both switches are on and this worker already asks the API to place calls."""
    from app.outreach.remote_dialer import RemoteDialer
    from app.tasks.worker_calls import ReturnCallsPass

    if not (settings.hung_up_auto_call and settings.hung_up_call_back) or not isinstance(build_dialer(settings), RemoteDialer):
        return None
    return ReturnCallsPass(settings.outreach_api_url.strip(), limit=min(5, max(1, int(settings.outreach_calls_per_run))))


def build_task_calls_pass(settings: Settings) -> Any:
    """The worker's request for the approved call lists: only where this worker already asks the API to place calls (the real dialer with its checked address). None otherwise."""
    from app.outreach.remote_dialer import RemoteDialer
    from app.tasks.worker_calls import TaskCallsPass

    if not isinstance(build_dialer(settings), RemoteDialer):
        return None
    return TaskCallsPass(settings.outreach_api_url.strip(), limit=min(5, max(1, int(settings.outreach_calls_per_run))))
