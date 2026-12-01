"""Wiring of speed to lead (job DR A3): the API's service and the worker's runner."""

from __future__ import annotations

import logging

from app.config import ConfigurationError, Settings
from app.outreach.repository import PostgrestOutreachRepository
from app.outreach.runner import Dialer, FakeDialer, OutreachRunner
from app.outreach.service import OutreachService

logger = logging.getLogger("app.outreach.wiring")


def build_outreach(rest_url: str, anon_key: str) -> OutreachService:
    return OutreachService(PostgrestOutreachRepository(rest_url, anon_key))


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
    raise ConfigurationError("OUTREACH_DIALER must be empty or 'fake' (no real telephony exists yet)")


def build_outreach_runner(settings: Settings, rest_url: str, anon_key: str) -> OutreachRunner:
    return OutreachRunner(PostgrestOutreachRepository(rest_url, anon_key), build_dialer(settings))
