"""Shapes the database's plain facts into the screens' answers (job AD / D3).

Pure functions: no I/O, nothing decided here. The database functions `today_summary`,
`agents_status` and `ai_usage_today` return numbers, ids, codes and
timestamps, read under the caller's own row-level security. These only choose words and
convert units.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from app.display_name import person_title, real_name
from app.errors import ApiError
from app.hardening import side_reads
from app.today.models import (
    AGENT_ORDER,
    AgentStatusOut,
    AiUsageOut,
    AiUsagePercentOut,
    AiUsageWeekOut,
    LastEvent,
    NeedsYouItem,
    RecentStep,
    Target,
    TodayCards,
    TodayOut,
)

# the items about a call that somebody must return (a person asked for, a visit asked for, an answer owed)
CALL_BACK_KINDS = ("person_requested", "visit_requested", "follow_up_owed", "hung_up")
MICROS_PER_PAISE = (
    10_000  # agent costs are kept in millionths of a rupee (100 paise = 1,000,000 micros)
)
UNKNOWN_CUSTOMER = "A customer"
logger = logging.getLogger("app.today")


def _bad(what: str) -> ApiError:
    return ApiError(502, "upstream_error", f"The data layer returned an unexpected {what}.")


def format_rupees(paise: int) -> str:
    """₹1,23,456.50 (Indian grouping: the last three digits, then pairs)."""
    whole, cents = divmod(abs(paise), 100)
    digits = str(whole)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join([*groups, tail])
    sign = "-" if paise < 0 else ""
    return f"{sign}₹{digits}.{cents:02d}"


def _int(value: Any, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise _bad(what)
    return value


def india_time(iso: str) -> str:
    """An ISO time as India time in plain words: "Tue 3 Nov, 10:00"."""
    from datetime import datetime, timedelta, timezone

    try:
        t = datetime.fromisoformat(iso).astimezone(timezone(timedelta(hours=5, minutes=30)))
    except ValueError:
        return "a time to confirm"
    return f"{t.strftime('%a')} {t.day} {t.strftime('%b')}, {t.strftime('%H:%M')}"


_REPLY_PRICE = {   # what an automatic WhatsApp reply costs (docs/contracts/reply-price.md)
    "reply_free_80": "{used} of your {free} free automatic replies this month are used. After that, 100 replies cost {price} credits, taken from your credits.",
    "reply_free_used": "Your {free} free automatic replies this month are used. From now on 100 replies cost {price} credits, taken from your credits. You have {wallet} credits.",
    "reply_free_used_add_credits": "Your {free} free automatic replies this month are used and you have {wallet} credits. Add credits, or your customers' messages wait for you.",
    "reply_credits_low": "Your credits are almost used up: {wallet} are left. Automatic replies and calls use them. Add credits so they do not stop.",
    "reply_credits_empty": "Your credits are used up, so the assistant does not answer on WhatsApp by itself. Your customers' messages wait for you. Add credits and it answers again.",
    "reply_paid_from_first": "Automatic WhatsApp replies cost {price} credits per 100, taken from your credits. You have {wallet} credits. With a phone number from us, 300 replies a month are free.",
}


def _summary(kind: str, ref: str, amount: int | None, customer: object = None) -> str:
    if kind == "quote_approval":
        total = format_rupees(amount) if amount is not None else "an amount to check"
        return f"Quote {ref} for {total} is ready for your approval."
    if kind == "followup_due":
        return f"A follow-up message (number {ref}) is drafted and waiting for your approval."
    if kind == "outbox_approval":
        return "A WhatsApp message to a customer is waiting for your approval."
    if kind == "call_approval":
        return "A request to phone a customer is waiting for your approval."
    if kind == "outreach_paused":
        if ref == "complaints":
            return "Calling is paused: 2 people asked us to stop in the last 10 days. Check your do-not-call list and your messages before calling again. It restarts by itself when the 10 days pass."
        return "Calling is paused: you reached the minutes you allowed." if ref == "cap_minutes" else "Calling is paused: you reached the day's limit."
    if kind == "topup_low":
        return "Your call minutes are at 80 percent of this month's allowance. Top up before they run out." if ref == "call_minutes" else "Your business messages are at 80 percent of this month's allowance. Top up before they run out."
    if kind == "topup_empty":
        return "Your call minutes are used up. Calls wait in a queue until you top up." if ref == "call_minutes" else "Your business messages are used up. They wait in the outbox until you top up."
    if kind == "voice_credits":
        return {
            "day_80": "Cartesia voice is at 80 percent of today's limit. Past the limit, calls in a Cartesia voice cannot speak.",
            "day_100": "Cartesia voice reached today's limit. Calls in a Cartesia voice cannot speak until tomorrow.",
            "month_80": "Cartesia voice is at 80 percent of this month's credits. Past them, overage charges apply.",
            "month_100": "Cartesia voice used this month's credits. Overage charges apply now.",
        }.get(ref, "Cartesia voice credits need a look.")
    if kind == "hot_lead_waiting":
        return "An interested customer is waiting: nobody has called back yet."
    if kind == "enquired_again":
        return "A customer you already know enquired again. Reply or call back: a repeat customer is a warm lead."
    if kind == "phone_needs_prices":
        return "Add your prices so the phone assistant can answer them: a price on each item, or a price list. Until then it tells callers the team will call back."
    if kind == "indiamart_key_expired":
        return "IndiaMART no longer accepts your key, so no new IndiaMART leads are coming in. A key lasts 7 days: paste a new one on the Connectors page."
    if kind == "whatsapp_payment_needed" and ref == "payment_replies":
        return "WhatsApp is not delivering your messages. Add a payment method at Meta."
    if kind == "whatsapp_payment_needed":
        return "WhatsApp cannot start conversations: your account at Meta has no payment method. Add one there, then send a message again."
    if kind == "auto_replies_paused" and ref == "away_message":
        return "The away message is paused: very many messages in the last 24 hours. You can answer your customers yourself. It starts again by itself."
    if kind == "auto_replies_paused":
        return "Automatic replies are paused: very many messages in the last 24 hours. You can answer your customers yourself. They start again by themselves."
    if kind in _REPLY_PRICE:   # ref: "used|free_limit|price_credits_per_100|wallet_credits|resets_on"
        used, free, price, wallet = (ref.split("|") + ["", "", "", ""])[:4]
        return _REPLY_PRICE[kind].format(used=used, free=free, price=price, wallet=wallet)
    if kind == "crm_push_failing":
        return f"{_TOOLS.get(ref, 'A connected tool')} is not receiving your results: some could not be sent after several tries. Open Connectors to see why."
    if kind == "credits_low":
        return "Your credits are almost used up: about 4 minutes of calls are left. Add credits so calls do not stop."
    if kind == "support_asks":
        return "Stack19 support asks to look at your account to help you. Open Settings, Privacy, Support visits to allow it (for 30 minutes) or say not now."
    if kind == "line_renewal":
        return "A monthly charge for your phone number or an extra line cannot be paid: there are not enough credits. Add credits so it keeps working."
    if kind == "message_needs_change":
        return f"WhatsApp sent the message \"{ref}\" back. Open Chats, Templates to see why and change it."
    if kind == "material_quote_approval":
        total = format_rupees(amount) if amount is not None else "an amount to check"
        return f"Materials quote {ref} for {total} is ready for your approval."
    if kind == "campaign_approval":
        return f"A {_CAMPAIGN_WORDS.get(ref, 'message campaign')} is drafted and waiting for your approval. Nothing is sent before you approve it."
    if kind == "visit_requested":
        return f"{real_name(customer) or 'A caller'} wants to visit on {india_time(ref)}. Book it in Visits, then mark it done."
    if kind == "visit_change_requested":   # ref: "<move or cancel>|<the visit's time>|<the new time, or nothing>|<clear or ask>"
        wish, before, after, how = (ref.split("|") + ["", "", ""])[:4]
        who = real_name(customer) or "A caller"
        sure = "" if how == "clear" else " It was not clear on the call: ask them first."
        if wish == "cancel":
            return f"{who} wants to cancel the visit on {india_time(before)}.{sure}"
        return f"{who} wants to move the visit from {india_time(before)} to {india_time(after) if after else 'another time'}.{sure}"
    if kind == "follow_up_owed":   # ref: "<why>|<the callback time the caller said, or nothing>"
        why, _, when = ref.partition("|")
        if why == "asked_to_be_called":
            at_time = f" (they said {india_time(when)})" if when else ""
            return f"A caller asked to be called back{at_time}. Call them, then mark it done."
        return "Your assistant told a caller that somebody would find out and get back to them. Find the answer, tell them, then mark it done."
    if kind == "hung_up":   # ref: "<hung_up or not_through>|<seconds>|<how many calls>"
        why, _, rest = ref.partition("|")
        seconds, _, calls = rest.partition("|")
        first = "A caller could not get through." if why == "not_through" else f"A caller hung up after {'1 second' if seconds in ('', '0', '1') else f'{seconds} seconds'}."
        return f"{first}{f' They called {calls} times.' if calls not in ('', '1') else ''} Call them from your phone, then mark it done."
    if kind == "refusal_to_check":   # (no recording is kept: it is read, not listened to)
        return "Perhaps they asked not to be called. Read that part of the call, then choose. Until then we do not call them automatically."
    if kind == "person_requested":
        return "A caller asked to talk to a person. Call them back, then mark it done."
    if kind == "fees_overdue":
        total = format_rupees(amount) if amount is not None else "fees"
        accounts = "1 fee account" if ref == "1" else f"{ref} fee accounts"
        return f"Fees are overdue on {accounts}: {total} in all. The fee list shows whose."
    held = format_rupees(amount) if amount is not None else "money"
    return f"Order {ref} is closed but still holds {held}. A refund may be owed."


_CAMPAIGN_WORDS = {"payment_due": "payment reminder", "fee_due": "fee reminder", "delivery_update": "delivery update", "event": "event message", "exam": "exam message", "holiday": "holiday message", "ptm": "parent-teacher meeting message", "info": "notice"}
# the "customer" of a row that is not about one customer
_TOOLS = {"hubspot": "HubSpot", "zoho_crm": "Zoho CRM", "leadsquared": "LeadSquared", "selldo": "Sell.Do", "pipedrive": "Pipedrive", "freshsales": "Freshsales", "kylas": "Kylas", "bitrix24": "Bitrix24",
          "salesforce": "Salesforce", "google_sheets": "Your Google Sheet", "airtable": "Airtable", "notion": "Notion"}
_NOT_A_CUSTOMER = {"crm_push_failing": "Connected tool", "fees_overdue": "Fees due", "voice_credits": "Voice credits", "message_needs_change": "WhatsApp message", "phone_needs_prices": "Phone assistant", "credits_low": "Balance", "line_renewal": "Balance", "indiamart_key_expired": "IndiaMART", "whatsapp_payment_needed": "WhatsApp", "auto_replies_paused": "WhatsApp"}


_STEP_TEXT = {
    "created": "Order started",
    "send_quote": "Quote marked as sent to the customer",
    "customer_accept": "Customer accepted the quote",
    "customer_decline": "Customer said no",
    "expire": "Quote expired",
    "request_advance": "Advance asked for",
    "start_preparation": "Preparation started",
    "dispatch": "Order dispatched",
    "deliver": "Order delivered",
    "cancel": "Order cancelled",
}


def _step_text(kind: str, amount: int | None) -> str:
    if kind == "record_payment":
        return f"Payment of {format_rupees(amount)} recorded" if amount else "Payment recorded"
    if kind == "record_refund":
        return f"Refund of {format_rupees(amount)} recorded" if amount else "Refund recorded"
    return _STEP_TEXT.get(kind, "Order updated")


def needs_item(row: dict[str, Any]) -> NeedsYouItem:
    """One waiting item as the screens show it (shared by Today and the notification feed, job BY)."""
    try:
        amount = row.get("amount_paise")
        return NeedsYouItem(
            kind=row["kind"],
            id=row["id"],
            customer=row.get("customer") or _NOT_A_CUSTOMER.get(str(row.get("kind")), UNKNOWN_CUSTOMER),
            city=row.get("city"),
            agent=row["agent"],
            summary=_summary(row["kind"], str(row["ref"]), amount, row.get("customer")),
            ref=str(row["ref"]),
            at=row["at"],
            amount_paise=amount,
            target=Target(type=row["target"]["type"], id=row["target"]["id"]),
        )
    except (KeyError, TypeError, ValueError, AttributeError):
        raise _bad("notification") from None


def visit_repeats(runtime: Any, token: str, tenant_id: uuid.UUID, needs: list[NeedsYouItem]) -> int:
    """How many of the waiting visit requests only repeat another one: the same person (the number they called from, as a label) and the same visit time, to the minute. Today draws them as ONE row "asked 3 times", so they are one thing to handle
    (owner, 27 Dec 2026). A call without a kept number is a person of its own."""
    asked = [i for i in needs if i.kind == "visit_requested" and i.target.type == "phone_call"]
    read = getattr(getattr(runtime, "calls", None), "same_callers", None)
    if read is None or len(asked) < 2:
        return 0
    who = read(token, tenant_id, [i.target.id for i in asked])
    known = [(who[i.target.id], i.ref[:16]) for i in asked if i.target.id in who]
    return len(known) - len(set(known))


_PEOPLE_READ = ("outbox_message", "call_request", "lead")


def name_people(runtime: Any, token: str, tenant_id: uuid.UUID, rows: Any) -> None:
    """The waiting rows named like everywhere else (app.display_name.person_title; owner, 27 Dec 2026): the database gives a row the company's name or "A caller", so a person who came in by WhatsApp or a call had no name here although Conversations and Calls
    show one. Only the rows without a real name are looked up, one read per kind of thing; a read that fails leaves the row as it was. Changes `rows`; nothing here is logged."""
    nameless: dict[str, list[dict[str, Any]]] = {}
    for row in rows or []:
        target = row.get("target") if isinstance(row, dict) else None
        if isinstance(target, dict) and row.get("customer") and (row["customer"] in ("A caller", UNKNOWN_CUSTOMER) or real_name(row["customer"]) is None):
            nameless.setdefault(str(target.get("type")), []).append(row)
    def look_up(kind: str, some: list[dict[str, Any]]) -> dict[str, str | None] | None:
        try:
            ids = [uuid.UUID(str(r["target"]["id"])) for r in some]
            if kind == "phone_call":
                read = getattr(getattr(runtime, "calls", None), "names", None)
                return {str(k): v for k, v in read(token, tenant_id, ids).items()} if read is not None else {}
            if kind in _PEOPLE_READ:
                read = getattr(getattr(runtime, "outbox", None), "people", None)
                return {k: person_title(v.get("full_name"), phone=v.get("phone")) for k, v in read(token, tenant_id, kind, ids).items()} if read is not None else {}
            return None   # a kind nobody can name: the rows stay as they are
        except Exception as exc:  # noqa: BLE001 - never a failed screen because of a name
            logger.info("needs-you names could not be read: kind=%s (%s)", kind, exc.__class__.__name__)
            return {}

    kinds = list(nameless.items())
    # fast-reads (30 Dec 2026): one read per kind, side by side; applied in the same order as before
    answers = side_reads.together(*(lambda kind=kind, some=some: look_up(kind, some) for kind, some in kinds))
    for (_kind, some), answer in zip(kinds, answers, strict=True):
        found = answer.value()
        if found is None:
            continue
        for row in some:
            name = found.get(str(row["target"]["id"])) or person_title(row["customer"] if row["customer"] not in ("A caller", UNKNOWN_CUSTOMER) else None)
            if name:
                row["customer"] = name


def needs_items(rows: Any) -> list[NeedsYouItem]:
    """The waiting items the screens can show. A row of a kind this API does not know yet (the database is ahead of a deploy) is LEFT OUT with a warning, never a failed Today: 4 Nov 2026, a
    model that knew only one plan turned a whole workspace's page into a 500."""
    out: list[NeedsYouItem] = []
    for row in rows or []:
        try:
            out.append(needs_item(row))
        except ApiError:
            logger.warning("needs-you item left out: kind=%s", str(row.get("kind") if isinstance(row, dict) else "?")[:40])
    return out


def mark_test_calls(calls: Any, token: str, tenant_id: uuid.UUID, needs: list[NeedsYouItem]) -> None:
    """Audit 22 Dec (item 25): a to-do made from a test call stays listed, marked `from_test_call`, so nobody rings a tester. No calls service, or a failing read, marks nothing."""
    items = [i for i in needs if i.target.type == "phone_call"]
    if calls is None or not items:
        return
    tests = calls.test_call_ids(token, tenant_id, [i.target.id for i in items])
    for item in items:
        item.from_test_call = item.target.id in tests


def shape_today(raw: Any) -> TodayOut:
    try:
        return _shape_today(raw)
    except (KeyError, TypeError, ValueError, AttributeError):
        raise _bad("Today answer") from None


def _shape_today(raw: Any) -> TodayOut:
    if not isinstance(raw, dict) or not isinstance(raw.get("cards"), dict):
        raise _bad("Today answer")
    cards = raw["cards"]
    needs: list[NeedsYouItem] = needs_items(raw.get("needs_you"))
    recent = [
        RecentStep(
            kind="order_step",
            order_ref=f"Order {row['order_no']}",
            customer=row.get("customer") or _NOT_A_CUSTOMER.get(str(row.get("kind")), UNKNOWN_CUSTOMER),
            text=_step_text(str(row["type"]), row.get("amount_paise")),
            at=row["at"],
            target=Target(type="order", id=row["order_id"]),
        )
        for row in (raw.get("recent") or [])[:5]
    ]
    return TodayOut(
        cards=TodayCards(
            waiting=_int(cards.get("waiting"), "count"),
            money_held_paise=_int(cards.get("money_held_paise"), "amount"),
            orders_open=_int(cards.get("orders_open"), "count"),
        ),
        needs_you=needs,
        recent=recent,
    )


def shape_ai_usage(raw: Any) -> AiUsageOut:
    """Today's AI spend in paise, for the Asia/Kolkata day (the database cuts the day).

    Money still reserved by a call in flight counts as spent (the cap counts it too), rounded
    UP; the cap is rounded DOWN, so the figure left never overstates what can still be used.
    """
    if not isinstance(raw, dict):
        raise _bad("usage answer")
    cap_micros = _int(raw.get("cap_micros"), "cap")
    used_micros = _int(raw.get("spent_micros"), "spend")
    spent = -(-used_micros // MICROS_PER_PAISE)
    cap = cap_micros // MICROS_PER_PAISE
    return AiUsageOut(spent_paise=spent, cap_paise=cap, left_paise=max(cap - spent, 0))


def shape_ai_usage_percent(raw: Any) -> AiUsagePercentOut:
    """Percentages are the database's (spent / allowance, rounded down, at most 100); this only checks the shape. No paise, no tokens exist in this answer."""
    if not isinstance(raw, dict):
        raise _bad("usage answer")
    today, month = (
        _int(raw.get("today_percent"), "percent"),
        _int(raw.get("month_percent"), "percent"),
    )
    if not (0 <= today <= 100 and 0 <= month <= 100):
        raise _bad("usage percent")
    try:
        return AiUsagePercentOut(
            today_percent=today,
            month_percent=month,
            resets_at_today=raw["resets_at_today"],
            resets_at_month=raw["resets_at_month"],
            state=raw["state"],
        )
    except (KeyError, ValueError):
        raise _bad("usage answer") from None


def shape_ai_usage_week(raw: Any) -> AiUsageWeekOut:
    """The database's percentage (rounded down, at most 100) and the reset time; this only checks the shape."""
    if not isinstance(raw, dict):
        raise _bad("usage answer")
    week = _int(raw.get("week_percent"), "percent")
    if not 0 <= week <= 100:
        raise _bad("usage percent")
    try:
        return AiUsageWeekOut(week_percent=week, resets_at_week=raw["resets_at_week"])
    except (KeyError, ValueError):
        raise _bad("usage answer") from None


JOBS: dict[str, str] = {
    "main": "Answers your questions about your business, with sources, and leaves drafts for you to approve. It sends nothing and sets no price.",
    "lead_finder": "Finds new businesses that may want to buy. Not built yet.",
    "researcher": "Reads public pages about a lead and writes down what it finds, with sources.",
    "requirement_analyst": "Reads an enquiry and lists what the customer asked for, to be checked.",
    "quote_writer": "Prepares a quote from the prices you set. A person approves it.",
    "followup_desk": "Drafts follow-up messages. A person approves and sends them.",
    "order_desk": "Keeps each order's steps, payments and refunds in order.",
}

_RUN_TEXT = {
    "succeeded": "Finished a run",
    "failed": "A run did not finish",
    "cancelled": "A run was cancelled",
    "expired": "A run ran out of time",
    "killed": "A run was stopped",
    "running": "Started a run",
}


_MAIN_TEXT = {
    "succeeded": "Answered a question",
    "failed": "Could not answer a question",
    "cancelled": "A question was stopped",
    "expired": "A question ran out of time",
    "killed": "A question was stopped",
    "running": "Started on a question",
}


def _target(raw: Any) -> Target | None:
    if not isinstance(raw, dict) or raw.get("type") not in ("quote", "lead", "enquiry", "order"):
        return None
    try:
        return Target(type=raw["type"], id=raw["id"])
    except (KeyError, ValueError):
        return None


def _last(text: str | None, at: Any, target: Any = None) -> LastEvent | None:
    if text is None or at is None:
        return None
    return LastEvent(text=text, at=at, target=_target(target))


_WHY_OFF = frozenset({"platform_off", "not_open_for_workspace", "workspace_off", "helper_off"})


def shape_agents(raw: Any) -> list[AgentStatusOut]:
    if not isinstance(raw, dict):
        raise _bad("agents answer")
    workspace_switch = raw.get("agents_enabled") is True

    def run_agent(key: str) -> tuple[str, LastEvent | None, str | None]:
        """ "switched_off" is a helper that exists and whose switch is off (the platform's, its own, or the workspace's); a helper that does not exist is "not_available"."""
        facts = raw.get(key) or {}
        on = (
            facts["switched_on"] if isinstance(facts.get("switched_on"), bool) else workspace_switch
        )
        state = (
            "switched_off" if not on else ("working" if facts.get("running") is True else "idle")
        )
        status = facts.get("last_status")
        words = _MAIN_TEXT if key == "main" else _RUN_TEXT
        why = facts.get("why_off") if state == "switched_off" and facts.get("why_off") in _WHY_OFF else None
        return (
            state,
            _last(
                words.get(str(status)) if status else None,
                facts.get("last_at"),
                facts.get("last_target"),
            ),
            why,
        )

    out: list[AgentStatusOut] = []
    for key in AGENT_ORDER:
        state = "idle"
        last: LastEvent | None = None
        why: str | None = None
        if key == "lead_finder":
            state = "not_available"
        elif key in ("main", "researcher", "requirement_analyst"):
            state, last, why = run_agent(key)
        elif key == "quote_writer":
            facts = raw.get(key) or {}
            last = _last(
                f"Prepared quote {facts['last_no']}" if facts.get("last_no") else None,
                facts.get("last_at"),
                facts.get("last_target"),
            )
        elif key == "followup_desk":
            facts = raw.get(key) or {}
            last = _last(
                f"Drafted follow-up message number {facts['last_touch']}"
                if facts.get("last_touch")
                else None,
                facts.get("last_at"),
                facts.get("last_target"),
            )
        else:
            facts = raw.get(key) or {}
            kind = facts.get("last_type")
            last = _last(
                _step_text(str(kind), None) if kind else None,
                facts.get("last_at"),
                facts.get("last_target"),
            )
        out.append(AgentStatusOut(agent=key, state=state, job=JOBS[key], last_event=last, why_off=why))  # type: ignore[arg-type]
    return out
