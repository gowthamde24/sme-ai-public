# ruff: noqa: E501
"""The worker's pass of the monthly phone number rent (NUMBER_RENT, off): it only calls the database function, at most every ten minutes. The rules are pgTAP 362."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

from app.config import Settings
from app.number_rent import BATCH, EVERY_SECONDS, build_number_rent_pass


class Rpc:
    def __init__(self, answer: dict[str, Any]) -> None:
        self.answer, self.calls = answer, []   # type: ignore[var-annotated]

    def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((token, function, args))
        return self.answer


def settings(on: bool) -> Settings:
    return cast(Settings, SimpleNamespace(number_rent=on))


def test_it_is_off_unless_the_setting_is_on() -> None:
    assert build_number_rent_pass(settings(False), "http://x", "k") is None


def test_it_asks_the_database_with_the_workers_token_and_not_more_often_than_every_ten_minutes() -> None:
    rpc = Rpc({"enabled": True, "seeded": 1, "renewed": 2, "grace": 1, "held": 0})
    now = {"t": 1000.0}
    run = build_number_rent_pass(settings(True), "http://x", "k", clock=lambda: now["t"], rpc=rpc)
    assert run is not None
    assert run("tok") == 3
    assert rpc.calls == [("tok", "number_rent_renew", {"p_limit": BATCH})]
    now["t"] += EVERY_SECONDS - 1
    assert run("tok") == 0 and len(rpc.calls) == 1
    now["t"] += 2
    assert run("tok") == 3 and len(rpc.calls) == 2


def test_a_database_switch_that_is_off_counts_for_nothing() -> None:
    rpc = Rpc({"enabled": False})
    run = build_number_rent_pass(settings(True), "http://x", "k", clock=lambda: 5.0, rpc=rpc)
    assert run is not None and run("tok") == 0
