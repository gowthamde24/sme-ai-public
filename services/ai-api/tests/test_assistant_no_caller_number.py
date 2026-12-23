"""23 Dec 2026 (owner's rule, docs/contracts/caller-number.md): no model reads any part of a caller's number. A person without a name is stored as "Caller ending 998" or "WhatsApp 4407"; the assistant's model
reads "a caller" / "a WhatsApp customer" instead, from every tool and from earlier answers. The screen keeps the name as it is."""

# ruff: noqa: E501
from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app.assistant import prompts
from app.assistant.runner import source_of
from app.assistant.tools import (
    Ctx,
    FindCustomersArgs,
    ListEnquiriesArgs,
    ListFollowupsArgs,
    ListLeadsArgs,
    ListOrdersArgs,
    ListQuotesArgs,
    NoArgs,
    Output,
    State,
    find_customers,
    get_today,
    list_enquiries,
    list_followups,
    list_leads,
    list_orders,
    list_quotes,
)
from app.browser_voice.fast_thread import FastThread
from app.display_name import without_number
from app.quotes import service as quote_service
from app.turns.service import conversation_lines

ID = str(uuid.UUID(int=0xABCDEF))
NAMES = [("Caller ending 998", "a caller", "998"), ("WhatsApp 4407", "a WhatsApp customer", "4407")]


class Db:
    def __init__(self, name: str, source: str = "whatsapp") -> None:
        self.name, self.source = name, source

    def rest_rows(self, what: str, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
        lead = {"company": {"name": self.name, "city": None}}
        rows: dict[str, list[dict[str, Any]]] = {
            "/companies": [{"id": ID, "name": self.name, "city": None}],
            "/leads": [{"id": ID, "company_id": ID, "status": "new", "source": self.source, "created_at": "2026-12-20", "updated_at": "2026-12-20", "company": None, "contact": {"full_name": self.name, "phone": "+919876500998"}}],
            "/enquiries": [{"id": ID, "lead_id": ID, "channel": "whatsapp", "received_at": "2026-12-20T05:00:00Z", "subject": None, "body": "is it there?", "lead": lead}],
            "/orders": [{"id": ID, "order_no": "O-12", "state": "accepted", "order_total_paise": 100, "advance_paise": 0, "lead": lead}],
            "/followup_drafts": [{"id": ID, "touch_number": 1, "status": "draft", "channel": "whatsapp", "lead_id": ID, "lead": lead}],
        }
        return rows.get(path, [])


class Today:
    def __init__(self, name: str) -> None:
        self.name = name

    def today_summary(self, token: str, tenant_id: uuid.UUID) -> Any:
        need = {"kind": "person_requested", "id": ID, "customer": self.name, "city": None, "agent": "followup_desk", "ref": "call", "amount_paise": None, "at": "2026-12-23T04:35:00Z", "target": {"type": "phone_call", "id": ID}}
        recent = {"order_no": "O-12", "customer": self.name, "type": "send_quote", "at": "2026-12-23T04:35:00Z", "order_id": str(uuid.UUID(int=5))}
        return {"cards": {"waiting": 1, "money_held_paise": 0, "orders_open": 0}, "needs_you": [need], "recent": [recent]}

    def nav_counts(self, token: str, tenant_id: uuid.UUID) -> Any:
        return {"new_leads": 0}


def ctx(name: str, source: str = "whatsapp") -> Ctx:
    runtime = SimpleNamespace(today=Today(name), integrations=None, quotes=SimpleNamespace(list_quotes=lambda *a, **k: [name]))
    return Ctx(db=Db(name, source), runtime=runtime, token="t", tenant=uuid.UUID(int=1), run_id=uuid.UUID(int=2), state=State())  # type: ignore[arg-type]


def read_by_the_model(out: Output) -> str:
    return prompts.result_block("zq81-delimiter", "t", "ok", out.items, out.facts).text


TOOLS: list[tuple[str, Callable[[Ctx], Output]]] = [
    ("get_today", lambda c: get_today(c, NoArgs())),
    ("list_quotes", lambda c: list_quotes(c, ListQuotesArgs())),
    ("list_orders", lambda c: list_orders(c, ListOrdersArgs())),
    ("find_customers", lambda c: find_customers(c, FindCustomersArgs(query="caller"))),
    ("list_leads", lambda c: list_leads(c, ListLeadsArgs())),
    ("list_enquiries", lambda c: list_enquiries(c, ListEnquiriesArgs())),
    ("list_followups", lambda c: list_followups(c, ListFollowupsArgs())),
]


@pytest.mark.parametrize(("name", "plain", "digits"), NAMES)
@pytest.mark.parametrize(("tool", "call"), TOOLS, ids=[t for t, _ in TOOLS])
def test_no_tool_gives_the_model_the_end_of_a_number_and_the_screen_keeps_the_name(tool: str, call: Callable[[Ctx], Output], name: str, plain: str, digits: str, monkeypatch: pytest.MonkeyPatch) -> None:
    quote = SimpleNamespace(id=uuid.UUID(ID), quote_no="Q-7", customer=name, status="draft", outcome=None, city=None, total_paise=100, valid_until=date(2026, 12, 31), enquiry_id=uuid.UUID(ID), pricing_kind="manual")
    monkeypatch.setattr(quote_service, "summary_out", lambda row: quote)
    out = call(ctx(name, "phone_call" if name.startswith("Caller") else "whatsapp"))
    text = read_by_the_model(out)
    assert out.items and plain in text and name not in text and digits not in text, text
    assert any(name in source_of(i).label for i in out.items), "the source line on the screen is as before"


def test_the_look_up_by_a_persons_name_too(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.tasks import resolver

    person = SimpleNamespace(lead_id=uuid.UUID(int=77), name="Caller ending 998", status="new", erased=False, archived=False)
    monkeypatch.setattr(resolver.DbContactSource, "by_name", lambda self, name, limit: [person])
    c = ctx("Ravi Traders")
    text = read_by_the_model(find_customers(c, FindCustomersArgs(query="caller")))
    assert "a caller (lead)" in text and "998" not in text


@pytest.mark.parametrize(("name", "source"), [("Caller ending 998", "whatsapp"), ("Sita", "phone_call")])
@pytest.mark.parametrize("asked", [False, True])
def test_the_phone_of_a_lead_that_came_from_a_call_is_not_read_even_when_numbers_are_asked_for(name: str, source: str, asked: bool) -> None:
    text = read_by_the_model(list_leads(ctx(name, source), ListLeadsArgs(with_numbers=asked)))
    assert "998" not in text and "open the lead to see it" in text


def test_a_real_name_and_ordinary_words_stay_as_they_are() -> None:
    for text in ("Ravi Textiles", "Order 998 for Sita", "on WhatsApp 2,600 rupees", "WhatsApp customer", "the caller asked"):
        assert without_number(text) == text
    assert without_number("Order O-12 for Caller ending 998 (demo)") == "Order O-12 for a caller (demo)"
    assert without_number("Number ending 4407") == "a customer"


HISTORY = [{"role": "user", "body": "who is WhatsApp 4407?", "language": "en"}, {"role": "assistant", "body": "Call back Caller ending 998 first.", "language": "en"}]


def test_an_older_answer_is_read_without_the_number_and_the_owners_words_as_typed() -> None:
    lines = conversation_lines(HISTORY)
    assert lines == ["owner: who is WhatsApp 4407?", "assistant: Call back a caller first."]
    chat = prompts.build_chat_request(delimiter="ab12ab12", question="and then?", language="en", history=HISTORY, today=datetime(2026, 12, 23, tzinfo=UTC), assistant_name="A", business_name="B", small=True)
    assert "998" not in "".join(b.text for b in chat.blocks) and "Call back a caller first" in "".join(b.text for b in chat.blocks)
    turns = FastThread._thread(SimpleNamespace(), SimpleNamespace(history=lambda *a: HISTORY), uuid.uuid4(), "next")  # type: ignore[arg-type]
    assert [t["content"] for t in turns] == ["who is WhatsApp 4407?", "Call back a caller first."]
