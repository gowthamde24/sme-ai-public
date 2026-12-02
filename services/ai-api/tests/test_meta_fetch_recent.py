""""Fetch recent leads" (1 Dec 2026: real leads were not arriving by webhook): only the connected Page's forms, no id from the caller, only leads made since the connection, through the same inbox; a fetched
lead never starts a call or a message. Invented values; no network."""

# ruff: noqa: E501
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.lead_sources import meta_routes
from app.lead_sources.meta import MetaError
from app.lead_sources.meta_connect import FETCH_FORMS, FETCH_TOTAL
from app.lead_sources.meta_graph import MetaLeadsGraph
from app.lead_sources.meta_repository import PostgrestMetaLeadsRepository
from tests.fakes import TENANT_A, TENANT_B
from tests.meta_leads_fakes import APP_SECRET
from tests.test_meta_leads_connect import code_of, owner
from tests.test_meta_leads_receiving import FORM_A, PAGE_A, PAGE_B, Setup, delivery, graph_lead

A = f"/v1/tenants/{TENANT_A.id}/lead-sources/meta"
B = f"/v1/tenants/{TENANT_B.id}/lead-sources/meta"


@pytest.fixture(autouse=True)
def _fresh_rate_window() -> None:
    meta_routes.FETCHES = meta_routes.SlidingWindow(3, 600)  # type: ignore[attr-defined]


def setup() -> Setup:
    s = Setup()
    s.world.graph.add_form(PAGE_B, "form-b-1", {"legal_content": {}})
    return s


def lead(s: Setup, page: str, lead_id: str, created: str, form: str = FORM_A, name: str = "Asha Test") -> None:
    s.world.graph.add_lead(page, lead_id, {**graph_lead(name, f"+00 90000 0{lead_id}"), "created_time": created, "form_id": form})


def press(s: Setup, base: str = A, who: str = "a_owner") -> Any:
    return s.client.post(f"{base}/fetch-recent", headers=owner(who))


def test_leads_made_since_the_connection_come_through_the_same_inbox_and_never_start_anything(caplog: pytest.LogCaptureFixture) -> None:
    s = setup()
    lead(s, PAGE_A, "1001", "2026-12-01T08:00:00+0000")
    lead(s, PAGE_A, "1002", "2026-11-01T08:00:00+0000", name="Old Test")   # before the connection
    lead(s, PAGE_B, "2001", "2026-12-01T08:00:00+0000", form="form-b-1", name="Other Business")
    with caplog.at_level(logging.INFO):
        r = press(s)
    assert r.status_code == 200 and r.json() == {"forms": 1, "found": 1, "added": 1, "already": 0}
    s.drain()
    assert [(str(t), row["external_id"], row["name"]) for t, row in s.repo.applied] == [(str(TENANT_A.id), "1001", "Asha Test")], "not the old one, not another business's"
    assert s.ran == 0, "a fetched lead never sets the standing rules going"
    assert next(i for i in s.repo.inbox if i["leadgen_id"] == "1001")["made_at"] == "2026-12-01T08:00:00+00:00", "dated when Meta says it was made, not today"
    assert "meta fetch recent: forms=1 found=1 added=1 already=0" in caplog.text
    for private in ("Asha Test", "90000 01001", "token-of-page-a", PAGE_A, "1001\""):
        assert private not in caplog.text, private
    assert press(s).json() == {"forms": 1, "found": 1, "added": 0, "already": 1}, "pressed again: nothing twice"


def test_a_lead_the_webhook_already_brought_is_not_added_again() -> None:
    s = setup()
    lead(s, PAGE_A, "1001", "2026-12-01T08:00:00+0000")
    s.post(delivery((PAGE_A, ["1001"])))
    s.drain()
    assert press(s).json() == {"forms": 1, "found": 1, "added": 0, "already": 1}
    assert len(s.repo.applied) == 1 and s.ran == 1, "the webhook's own arrival set the rules going as before"


def test_who_may_press_and_whose_page_is_read() -> None:
    s = setup()
    for who, expected in (("a_sales", 403), ("a_viewer", 403)):
        assert press(s, who=who).status_code == expected
    assert press(s, base=B, who="a_owner").status_code in (403, 404), "not a member of the other business"
    s.world.service.allowed = frozenset({TENANT_B.id})
    assert press(s).status_code == 404, "off the list: as if it did not exist"
    s.world.service.allowed = None
    s.world.graph.calls.clear()
    assert s.client.post(f"{A}/fetch-recent", headers=owner(), json={"page_id": PAGE_B, "form_id": "form-b-1", "leadgen_id": "2001"}).status_code == 200, "a body is not read"
    assert "form_lead_refs" in s.world.graph.calls
    assert all(i["tenant_id"] == str(TENANT_A.id) for i in s.repo.inbox)


def test_not_connected_reads_nothing() -> None:
    s = setup()
    s.client.post(f"{A}/disconnect", headers=owner(), json={})
    s.world.graph.calls.clear()
    assert code_of(press(s)) == (409, "not_connected") and "form_ids" not in s.world.graph.calls


def test_three_presses_in_ten_minutes() -> None:
    s = setup()
    assert [press(s).status_code for _ in range(3)] == [200, 200, 200]
    r = press(s)
    assert code_of(r) == (429, "meta_try_later") and int(r.headers["retry-after"]) > 0
    assert press(s, base=B, who="b_owner").status_code == 200, "each workspace has its own count"


def test_the_press_is_bounded_and_the_newest_are_taken() -> None:
    s = setup()
    for i in range(70):
        lead(s, PAGE_A, str(3000 + i), f"2026-12-01T08:{i // 60:02d}:{i % 60:02d}+0000")
    s.world.graph.form_lead_refs = lambda form_id, token, since, limit: [(str(3000 + i), f"2026-12-01T08:{i // 60:02d}:{i % 60:02d}+0000") for i in range(70)]  # type: ignore[assignment,method-assign]
    assert press(s).json()["found"] == FETCH_TOTAL == 50
    ids = {i["leadgen_id"] for i in s.repo.inbox}
    assert "3069" in ids and "3019" not in ids and FETCH_FORMS == 25


@pytest.mark.parametrize(("reason", "expected"), [("token", (409, "not_connected")), ("permission", (409, "meta_permission_missing")), ("rate", (429, "meta_try_later")), ("unreachable", (502, "meta_unavailable")), ("refused", (502, "meta_unavailable"))])
def test_metas_refusals_are_said_and_nothing_is_kept(reason: str, expected: tuple[int, str]) -> None:
    s = setup()
    lead(s, PAGE_A, "1001", "2026-12-01T08:00:00+0000")
    s.world.graph.fail["form_lead_refs"] = MetaError(reason)
    assert code_of(press(s)) == expected and s.repo.inbox == []


def test_without_the_migration_nothing_is_stored() -> None:
    s = setup()
    lead(s, PAGE_A, "1001", "2026-12-01T08:00:00+0000")
    s.repo.broken.add("receive_fetched")
    assert code_of(press(s)) == (503, "meta_receiving_unavailable") and s.repo.inbox == [] and s.repo.applied == []


def test_a_time_meta_writes_oddly_is_left_out() -> None:
    s = setup()
    for lead_id, created in (("1001", ""), ("1002", "yesterday"), ("1003", "2026-12-01T08:00:00"), ("1004", "2026-12-01T13:30:00+0530")):
        lead(s, PAGE_A, lead_id, created)
    assert press(s).json()["found"] == 1 and s.repo.inbox[0]["made_at"] == "2026-12-01T08:00:00+00:00"


def test_only_ids_and_times_are_asked_of_meta() -> None:
    seen: list[tuple[str, dict[str, str]]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, dict(request.url.params)))
        if request.url.path.endswith("/leadgen_forms"):
            return httpx.Response(200, json={"data": [{"id": "55"}, {"id": "x"}, {}]})
        return httpx.Response(200, json={"data": [{"id": "77", "created_time": "2026-12-01T08:00:00+0000", "field_data": [{"name": "full_name", "values": ["x"]}]}, {"id": "bad"}]})

    graph = MetaLeadsGraph("1", APP_SECRET, "3", client=httpx.Client(transport=httpx.MockTransport(answer)))
    assert graph.form_ids(PAGE_A, "page-token", 25) == ["55"]
    assert graph.form_lead_refs("55", "page-token", 1_796_000_000, 50) == [("77", "2026-12-01T08:00:00+0000")]
    path, params = seen[-1]
    assert path == "/v25.0/55/leads" and params["fields"] == "id,created_time" and params["limit"] == "50" and "appsecret_proof" in params and "access_token" not in params
    assert json.loads(params["filtering"]) == [{"field": "time_created", "operator": "GREATER_THAN", "value": 1_796_000_000}]


def test_the_repository_and_the_migration_agree_and_the_migration_makes_every_fetched_lead_late() -> None:
    sql = (Path(__file__).resolve().parents[3] / "supabase" / "migrations" / "20261231995100_meta_leads_fetched.sql").read_text()
    params = re.search(r"create function public\.scheduler_meta_leads_receive_fetched\(([^)]*)\)", sql)
    assert params is not None

    class Rpc:
        seen: tuple[str, set[str]] = ("", set())

        def object(self, token: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
            Rpc.seen = (name, set(args))
            return {}

    PostgrestMetaLeadsRepository("http://x", "k", rpc=Rpc()).receive_fetched("t", TENANT_A.id, "1", [])  # type: ignore[arg-type]
    assert Rpc.seen == ("scheduler_meta_leads_receive_fetched", {part.split()[0] for part in params.group(1).split(",")})
    assert "v_late := i.fetched or i.received_at < app.outbox_now() - interval ''24 hours'';" in sql
    before = (Path(__file__).resolve().parents[3] / "supabase" / "migrations" / "20261231994500_meta_leads_receiving.sql").read_text()
    assert "v_late := i.received_at < app.outbox_now() - interval '24 hours';" in before, "the line the migration changes"
