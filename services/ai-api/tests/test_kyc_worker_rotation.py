"""The worker's KYC pass asks a rotating window of the open verifications (fast-reads review, 30 Dec 2026): more than 50 abandoned ones never starve a newer shop."""

# ruff: noqa: E501

from __future__ import annotations

from app.business_kyc.service import ASK_PER_TICK, PENDING_FETCH, this_tick


def test_up_to_the_window_everything_is_asked_every_tick() -> None:
    rows = list(range(ASK_PER_TICK))
    assert this_tick(rows, 0) == rows and this_tick(rows, 7) == rows


def test_with_more_open_every_one_is_asked_within_a_few_ticks_and_never_more_than_the_window() -> None:
    for n in (51, 120, PENDING_FETCH):
        rows = list(range(n))
        asked: set[int] = set()
        ticks = -(-n // ASK_PER_TICK)   # ceil
        for minute in range(1000, 1000 + ticks):
            window = this_tick(rows, minute)
            assert len(window) == ASK_PER_TICK and len(set(window)) == ASK_PER_TICK
            asked |= set(window)
        assert asked == set(rows), f"{n} open: all asked within {ticks} ticks"


def test_the_newest_row_is_not_starved_behind_fifty_old_ones() -> None:
    rows = list(range(60))   # oldest first; 59 is the newest shop
    assert any(59 in this_tick(rows, m) for m in range(2))
