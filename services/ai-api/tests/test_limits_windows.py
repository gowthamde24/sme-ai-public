"""`legal` and `effective` on GET /limits (2 Dec 2026): computed from the REAL json of `app.limits_json` (a fixture taken from staging on 2 Dec 2026), through the strict models and through the route."""

# ruff: noqa: E501
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.activity import windows
from tests.fakes import TENANT_A, auth, make_client

REAL: dict[str, Any] = json.loads((Path(__file__).parent / "fixtures" / "limits_real_staging_2dec.json").read_text())


def test_the_real_database_json_gives_the_two_views_and_every_old_key_stays() -> None:
    out = windows.with_windows(REAL)
    assert set(REAL) <= set(out) and out["quiet_hours"] == REAL["quiet_hours"]
    parsed = windows.LimitsOut.model_validate(out)
    assert parsed.legal.calls.from_minute == 600 and parsed.legal.calls.to_minute == 1260
    # the demo business: assistant hours Mon-Sat 10:00-19:00 (1140 = 19:00), quiet messages 21:00-09:00
    assert parsed.effective.calls.days == [1, 2, 3, 4, 5, 6] and (parsed.effective.calls.from_minute, parsed.effective.calls.to_minute) == (600, 1140) and parsed.effective.calls.narrowed_by == "assistant"
    assert (parsed.effective.messages.quiet_start_hour, parsed.effective.messages.quiet_end_hour) == (21, 9)


@pytest.mark.parametrize(("opens", "closes", "want", "by"), [
    (540, 1140, (600, 1140), "law"),        # 09:00 is before the law allows
    (600, 1320, (600, 1260), "law"),        # 22:00 is after it
    (480, 1380, (600, 1260), "law"),
    (660, 1020, (660, 1020), "assistant"),  # inside the window: the stored hours stand
    (600, 1260, (600, 1260), "assistant"),
])
def test_calls_are_cut_to_the_legal_window(opens: int, closes: int, want: tuple[int, int], by: str) -> None:
    raw = json.loads(json.dumps(REAL))
    raw["quiet_hours"]["calls"].update(from_minute=opens, to_minute=closes)
    got = windows.effective(raw)["calls"]
    assert (got["from_minute"], got["to_minute"]) == want and got["narrowed_by"] == by


def test_hours_that_are_all_outside_the_law_allow_nothing() -> None:
    raw = json.loads(json.dumps(REAL))
    raw["quiet_hours"]["calls"].update(from_minute=1300, to_minute=1400)
    got = windows.effective(raw)["calls"]
    assert got["from_minute"] == got["to_minute"]   # an empty window


def test_a_workspace_with_nothing_saved_still_answers() -> None:
    out = windows.with_windows({"quiet_hours": {"messages": {"start_hour": 21, "end_hour": 9}, "calls": {"days": None, "from_minute": None, "to_minute": None, "holidays": None, "source": "default"}}})
    parsed = windows.LimitsOut.model_validate(out)
    assert (parsed.effective.calls.from_minute, parsed.effective.calls.to_minute) == (600, 1260) and parsed.effective.calls.days == []


class _Activity:
    def limits(self, token: str, tenant_id: Any) -> dict[str, Any]:
        out: dict[str, Any] = json.loads(json.dumps(REAL))
        return out

    def tighten(self, token: str, tenant_id: Any, changes: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, "limits": json.loads(json.dumps(REAL))}


def test_get_and_put_limits_carry_the_two_views_through_the_route() -> None:
    c, _ = make_client(activity=_Activity())
    base = f"/v1/tenants/{TENANT_A.id}/limits"
    got = c.get(base, headers=auth("a_owner")).json()
    assert got["legal"] == {"calls": {"from_minute": 600, "to_minute": 1260, "source": "law"}}
    assert got["effective"]["calls"] == {"days": [1, 2, 3, 4, 5, 6], "from_minute": 600, "to_minute": 1140, "holidays": [], "narrowed_by": "assistant"}
    assert got["effective"]["messages"] == {"quiet_start_hour": 21, "quiet_end_hour": 9, "source": "outbox_settings"}
    assert got["quiet_hours"] == REAL["quiet_hours"] and got["kinds"] == REAL["kinds"], "every old key is untouched"
    put = c.put(base, json={"messages_alone": False}, headers=auth("a_owner")).json()
    assert put["effective"] == got["effective"]
