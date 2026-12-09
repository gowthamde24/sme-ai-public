"""The monthly rent of a phone number (NUMBER_RENT, off; 9 Dec 2026): the worker's pass that asks the database to take the rent of the numbers whose month is over, from the credits wallet
(`public.number_rent_renew`, migration 20261231997904). The database decides everything (its own platform switch, the exempt workspaces, grace, held); this only calls it, at most every ten minutes,
with the worker's scheduler token. Nothing is released or deleted here."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

from app.config import Settings
from app.rpc_base import RpcClient

log = logging.getLogger("app.number_rent")

EVERY_SECONDS = 600
BATCH = 50


def build_number_rent_pass(settings: Settings, rest_url: str, anon_key: str, *, clock: Callable[[], float] = time.monotonic, rpc: Any = None) -> Callable[[str], int] | None:
    """None while NUMBER_RENT is off. Otherwise a function taking the scheduler token and returning how many numbers were renewed, grace-started or held in this run (0 when it was not time to ask)."""
    if not getattr(settings, "number_rent", False):
        return None
    client = rpc if rpc is not None else RpcClient(rest_url, anon_key)
    last = {"at": None}

    def run(token: str) -> int:
        now = clock()
        if last["at"] is not None and now - float(last["at"]) < EVERY_SECONDS:
            return 0
        last["at"] = now   # type: ignore[assignment]
        answer = client.object(token, "number_rent_renew", {"p_limit": BATCH})
        if not answer.get("enabled"):
            return 0
        done = int(answer.get("renewed") or 0) + int(answer.get("grace") or 0) + int(answer.get("held") or 0)
        if done or answer.get("seeded"):
            log.info("number rent: %s renewed, %s in grace, %s held, %s new", answer.get("renewed", 0), answer.get("grace", 0), answer.get("held", 0), answer.get("seeded", 0))
        return done

    return run
