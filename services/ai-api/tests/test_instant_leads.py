"""Instant leads (docs/contracts/instant-leads.md): the three reads, shaped.
The database decides who reads and what counts (pgTAP 305); here: the tabs' words, the pages, and
honest calling states."""

# ruff: noqa: E501
from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.config import Settings
from app.instant_leads import service
from app.instant_leads.wiring import InstantLeads, build_instant_leads
from tests.fakes import TENANT_A, TENANT_B, auth, make_client

BASE = f"/v1/tenants/{TENANT_A.id}/instant-leads"
CARDS = [{"kind": k, "status": s} for k, s in (
    ("website", "connected"), ("meta", "coming_soon"), ("click_to_whatsapp", "not_connected"),
    ("whatsapp", "not_connected"), ("sheets", "needs_attention"), ("indiamart", "not_connected"),
    ("email_forward", "coming_soon"), ("missed_calls", "coming_soon"),
    ("google_ads", "coming_soon"))]


def row(n: int, **over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": str(uuid.UUID(int=n)), "lead_id": str(uuid.UUID(int=100 + n)), "name": f"P{n}",
        "source": "website", "source_tag": "website_form", "kind": "first",
        "received_at": f"2026-12-01T0{n}:00:00+00:00", "message": None,
        "call": {"state": "not_planned", "at": None, "result": None, "reason": None}}
    return {**base, **over}


def waiting(n: int, attempts: int = 0, held: str | None = None) -> dict[str, Any]:
    return {"id": str(uuid.UUID(int=n)), "lead_id": str(uuid.UUID(int=100 + n)), "name": None,
            "source": "portals", "received_at": "2026-12-01T01:00:00+00:00",
            "due_at": f"2026-12-01T0{n}:30:00+00:00", "attempts": attempts,
            "last_result": "no_answer" if attempts else None, "held": held}


class Repo:
    def __init__(self, activity: list[Any] | None = None, queue: list[Any] | None = None,
                 pending: dict[str, Any] | None = None) -> None:
        self.rows, self.waiting, self.pending = activity or [], queue or [], pending
        self.asked: list[dict[str, Any]] = []

    def summary(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return {"sources": {"website": {"count_7d": 2, "count_total": 5,
                                        "last_at": "2026-12-01T03:00:00+00:00"},
                            "portals": {"count_7d": 0, "count_total": 1,
                                        "last_at": "2026-11-01T03:00:00+00:00"}},
                "queue": {"waiting_first_call": 1, "needs_retry": 0}, "rule_on": False,
                **({} if self.pending is None else {"pending": self.pending})}

    def activity(self, token: str, tenant_id: uuid.UUID, args: dict[str, Any]) -> list[Any]:
        self.asked.append(args)
        return self.rows[: args["p_limit"] + 1]

    def queue(self, token: str, tenant_id: uuid.UUID, args: dict[str, Any]) -> list[Any]:
        self.asked.append(args)
        return self.waiting[: args["p_limit"] + 1]


class Sources:
    def cards(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return CARDS


def client(repo: Repo, calling: Any = "off") -> Any:
    made, _ = make_client(instant_leads=InstantLeads(repo, calling), lead_sources=Sources())
    return made


def test_the_tabs_come_in_one_order_with_an_honest_word_each() -> None:
    got = client(Repo()).get(f"{BASE}/summary", headers=auth("a_owner"))
    assert got.status_code == 200, got.text
    body = got.json()
    assert [s["key"] for s in body["sources"]] == list(service.SOURCES)
    words = {s["key"]: s["state"] for s in body["sources"]}
    assert words == {"all": "needs_attention", "meta_ads": "not_connected",
                     "instagram_dm": "not_available", "whatsapp": "not_connected",
                     "website": "connected", "google_sheets": "needs_attention",
                     "portals": "not_connected", "other": "not_available"}
    counts = {s["key"]: (s["count_7d"], s["count_total"]) for s in body["sources"]}
    assert counts["all"] == (2, 6) and counts["website"] == (2, 5) and counts["meta_ads"] == (0, 0)
    assert body["sources"][0]["last_at"].startswith("2026-12-01T03:00")
    assert body["calling"] == {"mode": "off", "rule_on": False}
    assert got.headers["cache-control"] == "no-store"


def test_leads_on_the_way_are_counted_on_the_meta_tab_and_on_all() -> None:
    """3 Dec 2026: the New leads chip says '+1 on the way' while a Facebook lead is announced but not stored."""
    body = client(Repo(pending={"meta_ads": 2})).get(f"{BASE}/summary", headers=auth("a_owner")).json()
    by = {s["key"]: s["pending_count"] for s in body["sources"]}
    assert by["meta_ads"] == 2 and by["all"] == 2
    assert all(n == 0 for k, n in by.items() if k not in ("meta_ads", "all"))
    sales = client(Repo(pending={"meta_ads": 1})).get(f"{BASE}/summary", headers=auth("a_sales")).json()
    assert {s["key"]: s["pending_count"] for s in sales["sources"]}["meta_ads"] == 1   # every role that may read the summary


def test_an_older_database_answer_without_pending_counts_zero() -> None:
    body = client(Repo()).get(f"{BASE}/summary", headers=auth("a_owner")).json()
    assert all(s["pending_count"] == 0 for s in body["sources"])


def test_without_the_cards_a_tab_that_received_something_is_connected() -> None:
    words = service.states(None, {"website": 3})
    assert words["website"] == "connected" and words["whatsapp"] == "not_connected"
    assert words["instagram_dm"] == "not_available"


@pytest.mark.parametrize(("user", "status"), [("a_owner", 200), ("a_admin", 200),
                                              ("a_sales", 200), ("a_viewer", 403),
                                              ("b_owner", 404), (None, 401)])
def test_who_reads(user: str | None, status: int) -> None:
    for part in ("summary", "activity", "queue"):
        got = client(Repo()).get(f"{BASE}/{part}", headers=auth(user) if user else {})
        assert got.status_code == status, (part, got.text)
    assert TENANT_B.id != TENANT_A.id


def test_a_page_carries_a_cursor_only_when_there_is_more() -> None:
    repo = Repo(activity=[row(3), row(2), row(1)])
    api = client(repo)
    first = api.get(f"{BASE}/activity?limit=2", headers=auth("a_owner")).json()
    assert [i["name"] for i in first["items"]] == ["P3", "P2"] and first["next_cursor"]
    api.get(f"{BASE}/activity?limit=2&cursor={first['next_cursor']}&source=website&call=retry",
            headers=auth("a_owner"))
    assert repo.asked[-1] == {"p_source": "website", "p_call": "retry", "p_limit": 2,
                              "p_before_at": "2026-12-01T02:00:00+00:00",
                              "p_before_id": str(uuid.UUID(int=2))}
    last = api.get(f"{BASE}/activity?limit=3", headers=auth("a_owner")).json()
    assert len(last["items"]) == 3 and last["next_cursor"] is None


@pytest.mark.parametrize("query", ["cursor=nonsense", "limit=0", "limit=51", "source=files",
                                   "call=ringing"])
def test_a_bad_filter_or_cursor_is_a_422(query: str) -> None:
    got = client(Repo()).get(f"{BASE}/activity?{query}", headers=auth("a_owner"))
    assert got.status_code == 422, got.text


def test_with_calling_off_every_waiting_call_says_so() -> None:
    api = client(Repo(queue=[waiting(1), waiting(2, attempts=1, held="outside_hours")]))
    got = api.get(f"{BASE}/queue", headers=auth("a_owner")).json()
    assert [(i["group"], i["held"]) for i in got["items"]] == [
        ("waiting_first_call", "calling_off"), ("needs_retry", "calling_off")]
    assert "id" not in got["items"][0] and got["next_cursor"] is None


def test_with_the_test_double_the_databases_own_reason_is_kept() -> None:
    api = client(Repo(queue=[waiting(1), waiting(2, held="rule_paused")]), "test")
    got = api.get(f"{BASE}/queue", headers=auth("a_owner")).json()
    assert [i["held"] for i in got["items"]] == [None, "rule_paused"]


@pytest.mark.parametrize(("given", "mode"), [
    ({}, "off"), ({"outreach_dialer": "fake"}, "test"),
    ({"outreach_dialer": "fake", "api_env": "production"}, "off"),
    ({"outreach_dialer": "fake", "api_env": "production",
      "outreach_test_dialer": "allowed"}, "test")])
def test_the_page_says_off_unless_this_system_really_has_the_test_double(
        given: dict[str, str], mode: str) -> None:
    settings = Settings(_env_file=None, **given)  # type: ignore[arg-type, call-arg]
    assert build_instant_leads(settings, "http://rest.local", "anon").calling == mode


def test_nothing_built_is_a_503_not_an_empty_page() -> None:
    made, _ = make_client()
    got = made.get(f"{BASE}/summary", headers=auth("a_owner"))
    assert got.status_code == 503 and got.json()["error"]["code"] == "instant_leads_unavailable"


def test_every_kind_the_database_can_hold_is_a_first_or_a_repeat_to_the_page() -> None:
    """2 Dec 2026, staging: the activity list answered 500 because a live repeat enquiry is stored as 'again' (migration 980500: first | repeat | again) and the model knew two words."""
    import re
    from pathlib import Path

    sql = Path(__file__).resolve().parents[3].joinpath("supabase/migrations/20261231980500_repeat_enquiry.sql").read_text()
    held = set(re.findall(r"'([a-z]+)'", re.search(r"lead_arrivals_kind_check check \(kind in \(([^)]*)\)", sql).group(1)))  # type: ignore[union-attr]
    assert held == {"first", "repeat", "again"}
    repo = Repo(activity=[row(n, kind=kind) for n, kind in enumerate(sorted(held), start=1)])
    got = client(repo).get(f"{BASE}/activity?limit=10", headers=auth("a_owner"))
    assert got.status_code == 200, got.text
    kinds = {i["name"]: i["kind"] for i in got.json()["items"]}
    assert set(kinds.values()) == {"first", "repeat"} and sorted(kinds.values()).count("repeat") == 2
