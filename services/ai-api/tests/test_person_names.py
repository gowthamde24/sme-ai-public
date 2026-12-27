"""27 Dec 2026 (owner): one rule for a person's name in the Outbox, Today, Calls, Conversations and the notifications; and the visits job counts people, not the words "A caller"."""

# ruff: noqa: E501
from __future__ import annotations

import logging
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.display_name import NO_NAME, lead_title, person_title, real_name
from app.jobs import needs
from app.outbox.repository import MESSAGE_COLUMNS
from app.outbox.service import call_out, message_out
from app.telephony.service import CallsService, _who
from app.today import service as today
from app.visits.service import visit_out
from tests.outbox_fakes import call_row, message_row
from tests.visits_fakes import visit_row

PHONE = "+910000000123"
MADE_UP = {"name": "WhatsApp customer 84407a", "city": None}


@pytest.mark.parametrize(("names", "phone", "shown"), [
    (("Meena R", "Ravi"), PHONE, "Meena R"),                       # the saved name first
    (("Caller ending 123", "Ravi"), PHONE, "Ravi"),                # then the name said on the call
    (("WhatsApp 0123", None), PHONE, "Customer ending 123"),       # then the end of the number
    (("WhatsApp 0123",), None, "Customer ending 123"),
    (("Caller ending 998",), None, "Customer ending 998"),
    ((None, "Neelambari Silks"), None, "Neelambari Silks"),
    (("erased:1234567890ab",), None, None),
    ((None, ""), None, None),
])
def test_the_order_of_a_persons_name(names: tuple[Any, ...], phone: str | None, shown: str | None) -> None:
    assert person_title(*names, phone=phone) == shown


def test_our_own_words_for_a_number_are_never_a_name() -> None:
    assert real_name("Customer ending 123") is None and lead_title(None) == NO_NAME and lead_title("WhatsApp 4407", PHONE) == PHONE   # (the lists of leads keep the number)


def test_the_outbox_names_the_person_and_never_shows_the_number() -> None:
    assert "contact:contacts(full_name,phone)" in MESSAGE_COLUMNS
    row = message_row(uuid.uuid4(), contact={"full_name": "Meena R", "phone": PHONE}, lead={"company": MADE_UP})
    assert message_out(row).customer == "Meena R"
    out = message_out({**row, "contact": {"full_name": "WhatsApp 0123", "phone": PHONE}})
    assert out.customer == "Customer ending 123" and PHONE not in out.model_dump_json()
    assert message_out({**row, "contact": None}).customer is None
    assert call_out(call_row(uuid.uuid4(), contact={"full_name": "Meena R", "phone": PHONE}, lead={"company": MADE_UP})).customer == "Meena R"


def test_calls_use_the_name_said_when_the_contact_has_only_a_placeholder() -> None:
    assert _who({"contact_name": "Caller ending 123", "contact_phone": PHONE, "captured": {"name": "Ravi"}, "direction": "inbound"}) == "Ravi"
    assert _who({"contact_name": "Caller ending 123", "contact_phone": PHONE, "captured": {}, "direction": "inbound"}) == "Customer ending 123"
    assert _who({"captured": {"caller_ending": "998"}, "direction": "inbound"}) == "Customer ending 998"


def row(kind: str, target: str, id_: int, customer: str = "A caller", ref: str = "2026-12-28T05:30:00+00:00") -> dict[str, Any]:
    i = str(uuid.UUID(int=id_))
    return {"kind": kind, "id": i, "customer": customer, "city": None, "agent": "followup_desk", "ref": ref, "amount_paise": None, "at": "2026-12-27T05:00:00Z", "target": {"type": target, "id": i}}


class Calls:
    def __init__(self, names: dict[int, str] | None = None, phones: dict[int, str] | None = None) -> None:
        self.n, self.p = names or {}, phones or {}

    def names(self, token: str, tenant_id: uuid.UUID, ids: Any) -> dict[uuid.UUID, str]:
        return {uuid.UUID(int=k): v for k, v in self.n.items()}

    def call_back_numbers(self, token: str, tenant_id: uuid.UUID, ids: Any) -> dict[uuid.UUID, Any]:
        return {uuid.UUID(int=k): SimpleNamespace(phone=v) for k, v in self.p.items()}

    same_callers = CallsService.same_callers   # the real one: it hands out labels, never the numbers


class People:
    def people(self, token: str, tenant_id: uuid.UUID, kind: str, ids: Any) -> dict[str, Any]:
        if kind == "lead":
            raise RuntimeError("down")
        return {str(i): {"full_name": "Meena R", "phone": PHONE} for i in ids}


def test_today_and_the_notifications_name_the_waiting_rows(caplog: pytest.LogCaptureFixture) -> None:
    rows = [row("visit_requested", "phone_call", 1), row("outbox_approval", "outbox_message", 2, "WhatsApp customer 84407a"), row("followup_due", "lead", 3, "Enquiry 8a297f"), row("quote_approval", "quote", 4, "Asha"), row("hung_up", "phone_call", 5, "Caller ending 998")]
    with caplog.at_level(logging.DEBUG):
        today.name_people(SimpleNamespace(calls=Calls({1: "Ravi"}), outbox=People()), "t", uuid.uuid4(), rows)
    assert [r["customer"] for r in rows] == ["Ravi", "Meena R", "Enquiry 8a297f", "Asha", "Customer ending 998"]
    assert not any(w in caplog.text for w in ("Ravi", "Meena", "000123"))
    assert today.needs_items(rows)[0].summary.startswith("Ravi wants to visit on")


def test_the_visits_job_counts_people_not_the_words_a_caller() -> None:
    """"2 waiting for you" beside five requests: every nameless caller for one time was one item."""
    rows = [row("visit_requested", "phone_call", i) for i in (1, 2, 3, 4)] + [row("visit_requested", "phone_call", 5, ref="2026-12-29T05:30:00+00:00")]
    summary = {"cards": {"waiting": 5, "money_held_paise": 0, "orders_open": 0}, "needs_you": rows, "recent": []}
    repo = SimpleNamespace(today_summary=lambda token, tenant_id: summary)
    same = Calls(phones={1: PHONE, 2: PHONE, 3: "+910000000456", 5: PHONE})
    items = needs.items_of(SimpleNamespace(today=repo, calls=same), "t", uuid.uuid4())
    assert needs.count_by_job(items)["store_visits"] == 4   # 1 and 2 are one person; 3; 4 (no number); 5 asked for another time
    labels = same.same_callers("t", uuid.uuid4(), [])  # type: ignore[misc]
    assert labels[uuid.UUID(int=1)] == labels[uuid.UUID(int=2)] != labels[uuid.UUID(int=3)] and "+91" not in str(labels)
    assert PHONE not in str(items) and "+91" not in str(items), "the number never leaves the count"
    assert needs.count_by_job(needs.items_of(SimpleNamespace(today=repo, calls=None), "t", uuid.uuid4()))["store_visits"] == 5


def test_a_visit_of_a_nameless_caller_is_not_called_caller_9() -> None:
    assert visit_out(visit_row(uuid.uuid4(), contact_name="Caller ending 998", company_name="WhatsApp customer 84407a")).who == "Customer ending 998"
