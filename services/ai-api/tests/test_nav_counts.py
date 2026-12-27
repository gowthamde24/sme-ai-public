"""The sidebar's counts (docs/contracts/nav-counts.md; owner, 5 Nov 2026): GET /nav-counts, any member, one database read kept 30 s per person and workspace; every number may be null."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

from app.followups.repository import DueCandidates
from app.tenancy.repository import UpstreamError
from app.today import routes as today_routes
from tests.fakes import TENANT_A, TENANT_B, auth, make_client
from tests.test_person_names import PHONE, Calls, row
from tests.today_fakes import FakeTodayRepository

URL = f"/v1/tenants/{TENANT_A.id}/nav-counts"
BODY: dict[str, Any] = {
    "needs_you": 4, "prospects_needing_owner": 16, "lead_desk_waiting": 1, "new_leads": 3, "live_calls": 0, "unread_chats": 2, "followups_due": 5, "visits_today": 1, "quotes_waiting": 2, "ai_team_working": 1,
    "call_minutes": {"used": 12, "total": 100}, "ai_usage": {"used_paise": 4100, "allowance_paise": 90000, "period": "month"}, "plan": "growth", "as_of": "2026-11-05T12:00:00+00:00",
}


def world(body: dict[str, Any] | None = None, calls: Any = None) -> tuple[Any, FakeTodayRepository]:
    today_routes._nav_cache.clear()  # noqa: SLF001
    repo = FakeTodayRepository()
    repo.nav[TENANT_A.id] = body if body is not None else dict(BODY)
    client, _ = make_client(today=repo, **({"calls": calls} if calls else {}))
    return client, repo


def test_any_member_reads_the_counts_in_the_contracts_shape() -> None:
    client, repo = world()
    got = client.get(URL, headers=auth("a_viewer"))
    assert got.status_code == 200, got.text
    assert set(got.json()) == set(BODY) | {"followups_on", "visit_repeats"} and got.json()["call_minutes"] == {"used": 12, "total": 100} and got.json()["ai_usage"]["period"] == "month"
    assert repo.calls[0][0] == "nav_counts"


def test_nulls_pass_through_as_no_badge() -> None:
    nulls = {k: None for k in BODY if k != "as_of"} | {"as_of": BODY["as_of"]}
    client, _ = world(nulls)
    got = client.get(URL, headers=auth("a_sales")).json()
    assert all(got[k] is None for k in BODY if k != "as_of")


def test_one_read_per_person_every_30_seconds() -> None:
    client, repo = world()
    for _ in range(3):
        assert client.get(URL, headers=auth("a_owner")).status_code == 200
    assert [c[0] for c in repo.calls].count("nav_counts") == 1, "kept 30 s"
    client.get(URL, headers=auth("a_admin"))
    assert [c[0] for c in repo.calls].count("nav_counts") == 2, "another person: their own read (new_leads is per person)"
    key = next(iter(today_routes._nav_cache))  # noqa: SLF001
    at, value = today_routes._nav_cache[key]  # noqa: SLF001
    today_routes._nav_cache[key] = (at - 31, value)  # noqa: SLF001
    client.get(URL, headers=auth("a_owner"))
    assert [c[0] for c in repo.calls].count("nav_counts") == 3, "after 30 s: read again"


def test_another_workspace_is_404_and_a_bad_answer_is_502() -> None:
    client, _ = world()
    assert client.get(f"/v1/tenants/{TENANT_B.id}/nav-counts", headers=auth("a_owner")).status_code == 404
    client, repo = world()
    repo.nav[TENANT_A.id] = None
    assert client.get(URL, headers=auth("a_owner")).status_code == 502


# ---------------------------------------------------------------------------------------------------------------------------------- followups_on (22 Dec 2026)
class _Followups:
    """Only the due list's read: policy_in_force as given, or an upstream failure."""

    def __init__(self, in_force: bool | None) -> None:
        self.in_force = in_force
        self.calls: list[dict[str, Any]] = []

    def due_candidates(self, token: str, tenant_id: Any, *, after: Any, limit: int, scan_max: int) -> DueCandidates:
        self.calls.append({"after": after, "limit": limit, "scan_max": scan_max})
        if self.in_force is None:
            raise UpstreamError("down")
        return DueCandidates(policy_in_force=self.in_force, items=[], next_cursor=None)


def _with_followups(in_force: bool | None) -> tuple[Any, _Followups]:
    today_routes._nav_cache.clear()  # noqa: SLF001
    repo = FakeTodayRepository()
    repo.nav[TENANT_A.id] = dict(BODY)
    fol = _Followups(in_force)
    client, _ = make_client(today=repo, followups=fol)  # type: ignore[arg-type]
    return client, fol


def test_followups_on_true_when_a_policy_is_in_force_with_the_smallest_page() -> None:
    client, fol = _with_followups(True)
    got = client.get(URL, headers=auth("a_owner"))
    assert got.status_code == 200, got.text
    assert got.json()["followups_on"] is True
    assert fol.calls == [{"after": None, "limit": 1, "scan_max": 1}]


def test_followups_on_false_when_none_is_in_force() -> None:
    client, _ = _with_followups(False)
    assert client.get(URL, headers=auth("a_sales")).json()["followups_on"] is False


def test_followups_on_null_on_an_upstream_error_and_the_counts_still_come_back() -> None:
    client, _ = _with_followups(None)
    got = client.get(URL, headers=auth("a_admin"))
    assert got.status_code == 200, got.text
    assert got.json()["followups_on"] is None and got.json()["needs_you"] == 4


def test_followups_on_null_for_a_role_the_function_refuses_and_never_called() -> None:
    client, fol = _with_followups(True)
    got = client.get(URL, headers=auth("a_viewer"))
    assert got.status_code == 200 and got.json()["followups_on"] is None
    assert fol.calls == []


def test_followups_on_null_without_follow_ups_and_kept_with_the_counts() -> None:
    client, _ = world()
    assert client.get(URL, headers=auth("a_owner")).json()["followups_on"] is None
    client, fol = _with_followups(True)
    for _ in range(3):
        client.get(URL, headers=auth("a_owner"))
    assert len(fol.calls) == 1, "one extra read per 30 s per person, inside the kept answer"


def test_the_same_person_asking_again_for_the_same_visit_is_one_thing_in_the_menu_and_the_briefing() -> None:
    """Owner, 27 Dec 2026: three rows on Today, 5 in the menu. The number is the rows a person has to handle."""
    client, repo = world({**BODY, "needs_you": 6}, Calls(phones={1: PHONE, 2: PHONE, 3: PHONE, 4: "+910000000456", 5: PHONE, 6: PHONE}))
    rows = [row("visit_requested", "phone_call", i) for i in (1, 2, 3, 4)] + [row("visit_requested", "phone_call", 5, ref="2026-12-29T05:30:00+00:00"), row("person_requested", "phone_call", 6, ref="x")]
    repo.today[TENANT_A.id] = {"cards": {"waiting": 6, "money_held_paise": 0, "orders_open": 0}, "needs_you": rows, "recent": []}
    got = client.get(URL, headers=auth("a_owner")).json()
    assert (got["needs_you"], got["visit_repeats"]) == (4, 2), "1, 2 and 3 are one person and one time"
    today_routes._briefing_cache.clear()  # noqa: SLF001
    assert client.get(f"/v1/tenants/{TENANT_A.id}/today/briefing", headers=auth("a_owner")).json()["needs_you"] == 4


def test_a_failing_read_of_the_repeats_leaves_the_count_as_it_was() -> None:
    client, repo = world()
    got = client.get(URL, headers=auth("a_owner")).json()   # the fake has no Today for this workspace: nothing readable
    assert got["needs_you"] == 4 and got["visit_repeats"] is None
