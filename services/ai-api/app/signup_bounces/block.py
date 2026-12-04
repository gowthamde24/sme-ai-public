"""The sending block list as a plain check a sender can hold (docs/contracts/signup-bounces.md). A sender is built before the database account and the bounce service exist, so the check starts UNBOUND (nothing is
blocked) and is bound once they do. When unsure (unbound, no token, a failing read) the mail goes: the list must not stop a receipt by accident."""

# ruff: noqa: E501

from __future__ import annotations

import logging
from collections.abc import Callable

from app.signup_bounces.service import BounceService

logger = logging.getLogger("app.signup_bounces")


class BlockCheck:
    def __init__(self) -> None:
        self._service: BounceService | None = None
        self._token: Callable[[], str] | None = None

    def bind(self, service: BounceService | None, token: Callable[[], str] | None) -> None:
        self._service, self._token = service, token

    def __call__(self, address: str) -> bool:
        if self._service is None or self._token is None:
            return False
        try:
            return self._service.is_blocked(self._token(), address)
        except Exception as exc:  # noqa: BLE001 - never the reason a mail is lost
            logger.warning("signup_bounces: block list not asked (%s)", exc.__class__.__name__)
            return False


def for_worker(signup_bounces: bool, key: bytes | None, rest_url: str, anon_key: str, token: Callable[[], str]) -> BlockCheck:
    """The worker's check: bound only when SIGNUP_BOUNCES is on and the suppression key is set; the webhook secret is not needed to read the list."""
    check = BlockCheck()
    if signup_bounces and key is not None:
        from app.signup_bounces.repository import PostgrestMailEventRepository

        check.bind(BounceService(PostgrestMailEventRepository(rest_url, anon_key), key, ""), token)
    return check
