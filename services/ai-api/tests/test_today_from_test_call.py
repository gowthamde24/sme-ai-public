"""Audit 22 Dec, item 25: a to-do made from a test call stays on Today, marked `from_test_call`, so nobody rings a tester."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from app.telephony.service import CallsService
from app.today.service import mark_test_calls, needs_items

TENANT = uuid.UUID("11111111-1111-4111-8111-111111111111")
TEST_CALL = uuid.UUID("22222222-2222-4222-8222-222222222222")
REAL_CALL = uuid.UUID("33333333-3333-4333-8333-333333333333")
AT = datetime(2026, 12, 19, 12, 44, tzinfo=UTC).isoformat()


def item(kind: str, call: uuid.UUID, target: str = "phone_call") -> dict[str, Any]:
    return {"kind": kind, "id": str(uuid.uuid4()), "customer": "A caller", "city": None, "agent": "followup_desk", "ref": "", "at": AT, "amount_paise": None, "target": {"type": target, "id": str(call)}}


class Repo:
    def __init__(self, fails: bool = False) -> None:
        self.fails = fails
        self.asked: list[tuple[str, str]] = []

    def list_calls(self, token: str, tenant_id: uuid.UUID, state: str, limit: int, before: Any, bucket: str = "all", status: str | None = None) -> list[dict[str, Any]]:
        self.asked.append((state, bucket))
        if self.fails:
            raise RuntimeError("down")
        return [{"id": str(TEST_CALL), "sandbox": True}] if bucket == "test" else [{"id": str(TEST_CALL)}, {"id": str(REAL_CALL)}]


def test_items_from_a_test_call_are_marked_and_kept() -> None:
    repo = Repo()
    needs = needs_items([item("follow_up_owed", TEST_CALL), item("person_requested", REAL_CALL), item("quote_approval", TEST_CALL, target="quote")])
    mark_test_calls(CallsService(repo), "tok", TENANT, needs)
    assert [n.from_test_call for n in needs] == [True, False, False], "only the call items are looked at; a quote that happens to share the id is not"
    assert len(needs) == 3 and repo.asked == [("all", "test")]
    assert needs[0].model_dump(mode="json")["from_test_call"] is True


def test_a_failing_read_or_no_calls_service_marks_nothing() -> None:
    needs = needs_items([item("follow_up_owed", TEST_CALL)])
    mark_test_calls(CallsService(Repo(fails=True)), "tok", TENANT, needs)
    mark_test_calls(None, "tok", TENANT, needs)
    assert needs[0].from_test_call is False
    quiet = Repo()
    mark_test_calls(CallsService(quiet), "tok", TENANT, needs_items([item("quote_approval", TEST_CALL, target="quote")]))
    assert quiet.asked == [], "no call item: no read"
