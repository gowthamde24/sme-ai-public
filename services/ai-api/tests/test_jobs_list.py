"""Jobs, the thin list (planner 21 Nov 2026): GET /jobs and GET /jobs/today read what already runs from its own subsystem, with fakes (no database)."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.jobs import listing
from app.jobs.wiring import JobsRuntime
from tests.dr_outreach_fakes import rule_counts
from tests.fakes import TENANT_A, TENANT_B, auth, make_client

PACKS = Path(__file__).resolve().parents[3] / "packages" / "packs"
A = TENANT_A.id
JOBS = f"/v1/tenants/{A}/jobs"
TODAY = f"/v1/tenants/{A}/jobs/today"


def on() -> JobsRuntime:
    return JobsRuntime(directory=PACKS)


class Rules:
    def __init__(self, *rows: Any) -> None:
        self.rows = list(rows)

    def rules_counts(self, token: str, tenant_id: uuid.UUID) -> Any:
        return rule_counts(self.rows)

    def rules(self, token: str, tenant_id: uuid.UUID) -> list[Any]:
        raise AssertionError("the list never reads the rules themselves: Sales and Viewer may not")


def rule(active: bool = True, reason: str | None = None, *, source: str | None = None, off_day: int = 1) -> Any:
    rule_id = uuid.uuid4()
    return SimpleNamespace(id=rule_id, source=source or f"src_{rule_id.hex}", active=active, paused_reason=reason, paused_at=None if active else datetime(2026, 12, off_day, tzinfo=UTC), approved_at=datetime(2026, 11, 1, tzinfo=UTC))


class Numbers:
    def __init__(self, number: str | None, inbound_on: bool = False) -> None:
        self.number, self.inbound_on = number, inbound_on

    def line(self, token: str, tenant_id: uuid.UUID) -> Any:
        return SimpleNamespace(number=self.number, inbound_on=self.inbound_on)


class Finder:
    def __init__(self, reason: str = "ok", available: bool = True, access: str = "available") -> None:
        self.seen = SimpleNamespace(reason=reason, available=available, access=access)

    def availability(self, token: str, tenant_id: uuid.UUID) -> Any:
        return self.seen


class Campaigns:
    def __init__(self, *rows: dict[str, Any]) -> None:
        self.rows = list(rows)

    def list_campaigns(self, token: str, tenant_id: uuid.UUID, status: Any, limit: int, after: Any) -> list[dict[str, Any]]:
        return self.rows


def get(client: Any, path: str, user: str | None = "a_owner") -> Any:
    return client.get(path, headers=auth(user) if user else {})


def by_kind(body: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {j["kind"]: j for j in body["items"]}


def test_with_jobs_off_both_routes_are_404() -> None:
    client, _ = make_client()
    assert get(client, JOBS).status_code == 404
    assert get(client, TODAY).status_code == 404


@pytest.mark.parametrize(("user", "status"), [("a_owner", 200), ("a_admin", 200), ("a_sales", 200), ("a_viewer", 200), ("outsider", 404), (None, 401)])
def test_every_member_reads_the_list(user: str | None, status: int) -> None:
    client, _ = make_client(jobs=on())
    assert get(client, JOBS, user).status_code == status


def test_a_foreign_workspace_is_a_404() -> None:
    client, _ = make_client(jobs=on())
    assert get(client, f"/v1/tenants/{TENANT_B.id}/jobs", "a_owner").status_code == 404


def test_a_workspace_with_nothing_set_up_lists_the_jobs_as_off_and_never_fails() -> None:
    client, _ = make_client(jobs=on())
    r = get(client, JOBS)
    assert r.status_code == 200, r.text
    jobs = r.json()["items"]
    kinds = [j["kind"] for j in jobs]
    assert kinds[:5] == ["speed_to_lead", "answer_calls", "followups", "store_visits", "offers"]
    for j in jobs:
        assert set(j) == {"id", "kind", "custom_name", "employee_id", "assign_id", "enabled", "status", "result", "needs_you", "last_run_at", "fix", "plan_gate", "rules", "business_name_missing"}
        assert j["enabled"] is False and j["status"] in ("paused", "waiting")
        assert uuid.UUID(j["id"]) == listing.job_id(A, j["kind"])
    assert r.headers["etag"]


def test_the_job_ids_are_stable_and_differ_per_workspace_and_kind() -> None:
    assert listing.job_id(A, "offers") == listing.job_id(A, "offers")
    assert listing.job_id(A, "offers") != listing.job_id(B := TENANT_B.id, "offers")
    assert listing.job_id(A, "offers") != listing.job_id(A, "followups")
    assert B != A


def test_speed_to_lead_follows_its_rules() -> None:
    def kind(rules: Rules) -> dict[str, Any]:
        client, _ = make_client(jobs=on(), outreach=rules)
        return by_kind(get(client, JOBS).json())["speed_to_lead"]

    assert kind(Rules(rule(), rule()))["status"] == "running"
    assert kind(Rules(rule(), rule()))["enabled"] is True
    billing = kind(Rules(rule(), rule(False, "billing")))
    assert billing["status"] == "waiting" and billing["plan_gate"] == {"code": "billing_blocked"}
    assert kind(Rules(rule(False, "cap_calls")))["result"]["code"] == "cap_reached"
    assert kind(Rules(rule(False, "owner")))["status"] == "paused"
    assert kind(Rules())["result"]["code"] == "not_set_up" and kind(Rules())["rules"] == {"running": 0, "paused": 0, "running_call": 0, "running_message": 0}


def test_speed_to_lead_counts_one_rule_per_source_and_says_who_paused_it() -> None:
    def kind(*rows: Any) -> dict[str, Any]:
        client, _ = make_client(jobs=on(), outreach=Rules(*rows))
        return by_kind(get(client, JOBS).json())["speed_to_lead"]

    replaced = kind(rule(False, "owner", source="website"), rule(source="website"))
    assert replaced["enabled"] is True and replaced["result"]["code"] == "rules_on" and replaced["rules"] == {"running": 1, "paused": 0, "running_call": 1, "running_message": 0}
    # both off: the one that was on last speaks, whatever the order of the list
    held = rule(False, "cap_calls", source="website", off_day=20)
    for rows in ((rule(False, "owner", source="website", off_day=2), held), (held, rule(False, "owner", source="website", off_day=2))):
        assert kind(*rows)["result"]["code"] == "cap_reached" and kind(*rows)["rules"] == {"running": 0, "paused": 1, "running_call": 0, "running_message": 0}
    some = kind(rule(), rule(False, "owner"))
    assert some["enabled"] is False and some["result"]["code"] == "paused_by_owner" and some["rules"] == {"running": 1, "paused": 1, "running_call": 1, "running_message": 0}
    assert kind(rule(False, "staff"))["result"]["code"] == "paused_by_support"
    assert kind(rule(False, "staff"), rule(False, "owner"))["result"]["code"] == "paused_by_support"   # "paused by the owner" only when the owner paused all of them


@pytest.mark.parametrize("user", ["a_owner", "a_admin", "a_sales", "a_viewer"])
def test_every_role_is_told_the_same_true_numbers(user: str) -> None:
    client, _ = make_client(jobs=on(), outreach=Rules(rule(False, "owner"), rule(False, "owner")))
    job = by_kind(get(client, JOBS, user).json())["speed_to_lead"]
    assert job["result"]["code"] == "paused_by_owner" and job["rules"] == {"running": 0, "paused": 2, "running_call": 0, "running_message": 0}


def test_the_list_says_whether_the_business_name_is_missing() -> None:
    def job(status: Any) -> dict[str, dict[str, Any]]:
        client, _ = make_client(jobs=on(), assistant_status=status)
        return by_kind(get(client, JOBS).json())

    named, nameless = Status("ready"), Status("none", "not_live")
    named.seen.missing, nameless.seen.missing = [], ["business_name", "phone_number"]
    assert job(named)["answer_calls"]["business_name_missing"] is False
    assert job(nameless)["answer_calls"]["business_name_missing"] is True and job(nameless)["speed_to_lead"]["business_name_missing"] is None
    assert job(None)["answer_calls"]["business_name_missing"] is None   # not readable: not known, never "missing"


def test_answer_calls_needs_a_number_then_the_switch() -> None:
    def kind(numbers: Numbers) -> dict[str, Any]:
        client, _ = make_client(jobs=on(), phone_numbers=numbers)
        return by_kind(get(client, JOBS).json())["answer_calls"]

    assert kind(Numbers(None))["plan_gate"] == {"code": "no_number"}
    assert kind(Numbers("+912212345678"))["status"] == "paused"
    assert kind(Numbers("+912212345678", True))["status"] == "running"


class Status:
    """The assistant status ("My assistant"): the ONE rule the answer_calls job follows (19 Dec 2026)."""

    def __init__(self, phone: str, state: str = "live", held: bool = False) -> None:
        self.seen = SimpleNamespace(phone_number_state=phone, state=state, held_by_support=held)

    def status(self, token: str, tenant_id: uuid.UUID) -> Any:
        return self.seen


def test_answer_calls_follows_the_assistant_status_not_the_old_line() -> None:
    def kind(status: Status, numbers: Numbers | None = None) -> dict[str, Any]:
        client, _ = make_client(jobs=on(), phone_numbers=numbers or Numbers(None), assistant_status=status)
        return by_kind(get(client, JOBS).json())["answer_calls"]

    # a VoiceLink number the old line read cannot see (it answers None): the status says ready and live, so the job runs
    ready = kind(Status("ready", "live"))
    assert ready["status"] == "running" and ready["result"]["code"] == "answering" and ready.get("plan_gate") is None
    assert kind(Status("ready", "not_live"))["result"]["code"] == "line_not_switched_on"
    assert kind(Status("ready", "in_training"))["result"]["code"] == "line_not_switched_on"
    assert kind(Status("ready", "paused"))["result"]["code"] == "paused_by_owner"
    assert kind(Status("ready", "paused", held=True))["result"]["code"] == "paused_by_support"
    waiting = kind(Status("getting_ready", "not_live"))
    assert waiting["status"] == "waiting" and waiting["result"]["code"] == "number_getting_ready" and waiting.get("plan_gate") is None
    none = kind(Status("none", "not_live"), Numbers("+912212345678", True))   # the status wins over an old line row
    assert none["status"] == "waiting" and none["plan_gate"] == {"code": "no_number"}


def test_answer_calls_uses_the_old_line_only_when_the_status_cannot_be_read() -> None:
    class Broken:
        def status(self, token: str, tenant_id: uuid.UUID) -> Any:
            raise RuntimeError("down")

    client, _ = make_client(jobs=on(), phone_numbers=Numbers("+912212345678", True), assistant_status=Broken())
    assert by_kind(get(client, JOBS).json())["answer_calls"]["status"] == "running"


def test_offers_follow_the_offer_campaigns_only() -> None:
    def kind(*rows: dict[str, Any]) -> dict[str, Any]:
        client, _ = make_client(jobs=on(), campaigns=Campaigns(*rows))
        return by_kind(get(client, JOBS).json())["offers"]

    assert kind({"kind": "offer", "status": "running"})["status"] == "running"
    assert kind({"kind": "offer", "status": "done"})["status"] == "done"
    assert kind({"kind": "fee_due", "status": "running"})["result"]["code"] == "no_offer_yet"


def test_the_researcher_is_left_out_for_a_business_that_never_has_it() -> None:
    client, _ = make_client(jobs=on(), lead_finder=Finder("not_for_this_business", False, "hidden"))
    assert "researcher" not in by_kind(get(client, JOBS).json())
    client, _ = make_client(jobs=on(), lead_finder=Finder())
    assert by_kind(get(client, JOBS).json())["researcher"]["status"] == "running"
    client, _ = make_client(jobs=on(), lead_finder=Finder("ok", False, "limit_reached"))
    used = by_kind(get(client, JOBS).json())["researcher"]
    assert used["status"] == "waiting" and used["plan_gate"] == {"code": "minutes_used"}


def test_a_subsystem_that_fails_gives_an_off_job_not_a_500() -> None:
    class Broken:
        def rules_counts(self, token: str, tenant_id: uuid.UUID) -> Any:
            raise RuntimeError("down")

    client, _ = make_client(jobs=on(), outreach=Broken())
    r = get(client, JOBS)
    assert r.status_code == 200
    job = by_kind(r.json())["speed_to_lead"]
    assert job["result"]["code"] == "not_readable" and job["rules"] is None   # not known, never "nothing runs"


def test_today_has_the_jobs_the_assistant_name_and_an_empty_needs_you() -> None:
    client, _ = make_client(jobs=on())
    r = get(client, TODAY)
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"jobs", "needs_you", "assistant"}
    assert body["needs_you"] == [] and "name" in body["assistant"] and len(body["jobs"]) >= 5


def test_the_answer_has_an_etag_and_304_on_a_repeat() -> None:
    client, _ = make_client(jobs=on())
    first = get(client, JOBS)
    again = client.get(JOBS, headers={**auth("a_owner"), "If-None-Match": first.headers["etag"]})
    assert again.status_code == 304
