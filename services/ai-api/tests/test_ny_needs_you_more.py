"""Needs you gains three kinds (migration 20261228100000; C2's requests on the owner's list, 4 Nov 2026), and a kind the API does not know yet is LEFT OUT instead of failing the whole Today (the lesson of the
same day: a model that knew one plan made a workspace's page answer 500)."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

from app.today.service import needs_item, needs_items, shape_today

T = str(uuid.UUID(int=0xA))


def row(kind: str, ref: str, amount: int | None, target: str, customer: str | None = "Sri Sai Builders") -> dict[str, Any]:
    return {"kind": kind, "id": str(uuid.uuid4()), "customer": customer, "city": "Anantapur", "agent": "quote_writer" if kind == "material_quote_approval" else "followup_desk", "ref": ref,
            "amount_paise": amount, "at": "2026-11-04T10:00:00Z", "target": {"type": target, "id": str(uuid.uuid4())}}


def test_a_draft_materials_quote_reads_like_a_quote() -> None:
    item = needs_item(row("material_quote_approval", "7", 4200000, "material_quote"))
    assert item.summary == "Materials quote 7 for ₹42,000.00 is ready for your approval." and item.target.type == "material_quote" and item.customer == "Sri Sai Builders"


def test_a_draft_campaign_says_what_it_is_and_that_nothing_is_sent() -> None:
    item = needs_item(row("campaign_approval", "fee_due", None, "campaign", customer="Term 2 fee reminder"))
    assert item.summary == "A fee reminder is drafted and waiting for your approval. Nothing is sent before you approve it."
    assert needs_item(row("campaign_approval", "something_new", None, "campaign")).summary.startswith("A message campaign is drafted")


def test_a_schools_overdue_fees_are_a_count_and_a_total_never_a_name() -> None:
    item = needs_item(row("fees_overdue", "3", 1250000, "fees", customer=None))
    assert item.customer == "Fees due" and item.summary == "Fees are overdue on 3 fee accounts: ₹12,500.00 in all. The fee list shows whose."
    assert needs_item(row("fees_overdue", "1", 500000, "fees", customer=None)).summary.startswith("Fees are overdue on 1 fee account:")


def test_a_kind_the_api_does_not_know_is_left_out_and_today_still_answers() -> None:
    rows = [row("quote_approval", "4", 100000, "quote"), row("a_kind_from_the_future", "x", None, "quote"), row("fees_overdue", "2", 7500, "fees", customer=None),
            {**row("quote_approval", "5", 1, "quote"), "target": {"type": "somewhere_new", "id": str(uuid.uuid4())}}]
    assert [i.kind for i in needs_items(rows)] == ["quote_approval", "fees_overdue"]
    today = shape_today({"cards": {"waiting": 4, "money_held_paise": 0, "orders_open": 0}, "needs_you": rows, "recent": []})
    assert [i.kind for i in today.needs_you] == ["quote_approval", "fees_overdue"]


def test_a_phone_line_without_a_price_list_is_one_plain_item_that_opens_the_price_list() -> None:
    """28 Nov 2026: the owner sees before the first real call that the phone assistant cannot answer prices yet."""
    item = needs_item(row("phone_needs_prices", "price_list", None, "price_list", customer=None))
    assert item.summary == "Add your prices so the phone assistant can answer them: a price on each item, or a price list. Until then it tells callers the team will call back."
    assert item.customer == "Phone assistant" and item.target.type == "price_list" and item.amount_paise is None


def test_no_payment_method_at_meta_is_one_plain_item_that_opens_the_whatsapp_settings() -> None:
    """26 Dec 2026: a first message was accepted and then refused (131042); the Owner is told once, in plain words."""
    item = needs_item(row("whatsapp_payment_needed", "payment", None, "whatsapp", customer=None))
    assert item.customer == "WhatsApp" and item.target.type == "whatsapp" and item.amount_paise is None
    assert item.summary.startswith("WhatsApp cannot start conversations: your account at Meta has no payment method.")
    replies = needs_item(row("whatsapp_payment_needed", "payment_replies", None, "whatsapp", customer=None))   # 29 Dec 2026: replies inside the 24 hours are refused too
    assert replies.summary == "WhatsApp is not delivering your messages. Add a payment method at Meta." and replies.target.type == "whatsapp"


def test_paused_automatic_replies_are_one_plain_item_that_opens_the_chats() -> None:
    """27 Dec 2026: 5,000 messages handled in 24 hours: the Owner is told, and can answer themself."""
    item = needs_item(row("auto_replies_paused", "auto_replies", None, "whatsapp", customer=None))
    assert item.customer == "WhatsApp" and item.target.type == "whatsapp" and item.amount_paise is None
    assert item.summary.startswith("Automatic replies are paused") and "answer your customers yourself" in item.summary
    away = needs_item(row("auto_replies_paused", "away_message", None, "whatsapp", customer=None))
    assert away.summary.startswith("The away message is paused"), "27 Dec 2026, migration 20261231998850: 200 in 24 hours, the same item"


def test_a_refused_indiamart_key_is_one_plain_item_that_opens_the_lead_sources_page() -> None:
    """25 Nov 2026: the scheduled pull found the key refused; the Owner is told, once, in plain words."""
    item = needs_item(row("indiamart_key_expired", "key", None, "lead_sources", customer=None))
    assert item.customer == "IndiaMART" and item.target.type == "lead_sources" and item.amount_paise is None
    assert item.summary.startswith("IndiaMART no longer accepts your key") and "paste a new one" in item.summary
