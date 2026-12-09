# ruff: noqa: E501
"""Calls the SERVER makes for a signed-in person (9 Dec 2026). A WhatsApp account, a phone-number registration and a phone number are bound to a workspace by the server's own identity (the scheduler account the phone
server already uses), after the server has checked with the other side; the database function names the person it acts for and checks that person is an Owner of the workspace (migration 20261231997895).
Where no server identity is configured (a laptop, a test) the person's own token calls the old function, which the database allows only while its switch `client_account_saves` is on."""

from __future__ import annotations

import base64
import json
from collections.abc import Callable
from typing import Any


def user_of(token: str) -> str | None:
    """The `sub` of a token the API has already verified (it is read, not checked, here)."""
    try:
        payload = token.split(".")[1]
        return str(json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))).get("sub")) or None
    except (IndexError, ValueError, TypeError):
        return None


def server_token_of(settings: Any, config: Any) -> Callable[[], str] | None:
    """The server's sign-in (the scheduler account), or None when it is not configured."""
    if not settings.scheduler_email or settings.scheduler_password is None:
        return None
    import httpx

    from app.scheduler.session import PrincipalSession

    return PrincipalSession(
        f"{config.supabase_url}/auth/v1", config.anon_key, str(settings.scheduler_email), settings.scheduler_password.get_secret_value(), client=httpx.Client(timeout=httpx.Timeout(10.0, connect=5.0))
    ).token
