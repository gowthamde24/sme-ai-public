"""The worker's KYC pass asks a rotating window of the open verifications (fast-reads review, 30 Dec 2026): more than 50 abandoned ones never starve a newer shop."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

from app.business_kyc.service import ASK_PER_TICK, PENDING_FETCH, this_tick


def test_up_to_the_window_everything_is_asked_every_tick() -> None:
    rows = list(range(ASK_PER_TICK))
    assert this_tick(rows, 0) == rows and this_tick(rows, 7) == rows


def test_with_more_open_every_one_is_asked_within_a_few_ticks_and_never_more_than_the_window() -> None:
    for n in (51, 120, PENDING_FETCH):
        rows = list(range(n))
        asked: set[int] = set()
        ticks = -(-n // ASK_PER_TICK)   # ceil
        for k in range(ticks):
            window = this_tick(rows, k * ASK_PER_TICK)
            assert len(window) == ASK_PER_TICK and len(set(window)) == ASK_PER_TICK
            asked |= set(window)
        assert asked == set(rows), f"{n} open: all asked within {ticks} ticks"


def test_the_newest_row_is_not_starved_behind_fifty_old_ones() -> None:
    rows = list(range(60))   # oldest first; 59 is the newest shop
    assert any(59 in this_tick(rows, start) for start in (0, ASK_PER_TICK))


def test_the_pass_starts_at_a_random_row_so_no_cadence_can_lock_the_window(monkeypatch: Any) -> None:
    from app.business_kyc import service

    starts: list[int] = []
    def pick(n: int) -> int:
        starts.append(n)
        return 37

    monkeypatch.setattr("app.business_kyc.service.secrets.randbelow", pick)
    seen: list[Any] = []

    class Rpc:
        def call(self, token: str, function: str, args: Any) -> Any:
            seen.append((function, args))
            return [{"tenant_id": str(i), "client_id": i} for i in range(100)] if function == "business_client_pending" else None

    asked: list[int] = []

    class Api:
        def kyc_status(self, client_id: int) -> dict[str, Any]:
            asked.append(client_id)
            return {}

    svc = service.BusinessKycService(None, Api(), return_url="https://example.test")  # type: ignore[arg-type]
    monkeypatch.setattr(svc, "release_due", lambda *a: None)
    monkeypatch.setattr(svc, "note_stock", lambda *a: None)
    svc.refresh_pending("sys", Rpc())  # type: ignore[arg-type]
    assert starts == [100] and asked == [(37 + i) % 100 for i in range(ASK_PER_TICK)]
    assert seen[0] == ("business_client_pending", {"p_limit": PENDING_FETCH})
