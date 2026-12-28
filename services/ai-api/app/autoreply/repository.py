"""The worker's three calls for the automatic WhatsApp reply (job DY): the registered scheduler account's token, the database decides everything it hands out and accepts."""

from __future__ import annotations

import uuid
from typing import Any, Protocol

from app.rpc_base import RpcClient

OFFER_DAYS = 8   # how far ahead free times are looked for: a week that is full or closed still finds the next one (public.visit_slots_for_call reads at most 8 days)


class AutoReplyRepository(Protocol):
    def pending(self, token: str, limit: int) -> list[dict[str, Any]]: ...
    def submit(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None, hold: bool) -> dict[str, Any]: ...
    def skip(self, token: str, enquiry_id: uuid.UUID, note: str) -> dict[str, Any]: ...
    def notes(self, token: str, tenant_id: uuid.UUID) -> str: ...
    def note(self, token: str, enquiry_id: uuid.UUID, promise: bool, kind: str | None, item: str | None, needed_by: str | None, product: str | None) -> dict[str, Any]: ...


class PostgrestAutoReplyRepository:
    def __init__(self, rest_url: str, anon_key: str, *, rpc: RpcClient | None = None) -> None:
        self._rpc = rpc or RpcClient(rest_url, anon_key, {})

    def pending(self, token: str, limit: int) -> list[dict[str, Any]]:
        return self._rpc.array(token, "scheduler_auto_reply_pending", {"p_limit": limit})

    def claim_failed(self, token: str, kind: str, ref: uuid.UUID) -> dict[str, Any]:
        """This row could not be handled: it waits before it is offered again (app/claim_waits.py)."""
        return self._rpc.object(token, "scheduler_claim_failed", {"p_kind": kind, "p_ref": str(ref)})

    def submit(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None, hold: bool, *, hold_reason: str | None = None) -> dict[str, Any]:
        """`hold_reason`: why a price reply waits (prices.HOLDS); only then the six-argument submit of migration 20261231998869, which puts it on the waiting message for the app's button."""
        args: dict[str, Any] = {"p_enquiry_id": str(enquiry_id), "p_text": text, "p_language": language, "p_gloss_en": gloss_en, "p_hold": hold}
        return self._rpc.object(token, "scheduler_auto_reply_submit", args | ({"p_hold_reason": hold_reason} if hold_reason is not None else {}))

    def submit_held(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None, hold_reason: str) -> dict[str, Any]:
        """A reply held for a person with the database's word for why (a price reply's hold, prices.HOLDS): the waiting message's reason becomes it (migration 20261231998869)."""
        return self.submit(token, enquiry_id, text, language, gloss_en, True, hold_reason=hold_reason)

    def visit_words_pending(self, token: str, limit: int) -> list[dict[str, Any]]:
        """Messages of customers with a booked visit we wrote to them about, whatever the business's reply switches are (migration 20261231998848; visit_words.py)."""
        return self._rpc.array(token, "scheduler_visit_words_pending", {"p_limit": limit})

    def visit_words_seen(self, token: str, enquiry_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "scheduler_visit_words_seen", {"p_enquiry_id": str(enquiry_id)})

    def visit_words_submit(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None, hold: bool) -> dict[str, Any]:
        return self._rpc.object(token, "scheduler_visit_words_submit", {"p_enquiry_id": str(enquiry_id), "p_text": text, "p_language": language, "p_gloss_en": gloss_en, "p_hold": hold})

    def visit_confirmations_due(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return self._rpc.array(token, "scheduler_visit_confirmations_due", {"p_tenant_id": str(tenant_id)})

    def visit_confirmation_send(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._rpc.object(token, "scheduler_visit_confirmation_send", args)

    def skip(self, token: str, enquiry_id: uuid.UUID, note: str) -> dict[str, Any]:
        return self._rpc.object(token, "scheduler_auto_reply_skip", {"p_enquiry_id": str(enquiry_id), "p_note": note})

    def fact_pack(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """What a phone call may state about the business (hours, the owner's FAQs, the catalogue and the owner's lists), read for ONE workspace by the registered scheduler account (migration 20261231988600 and later)."""
        return self._rpc.object(token, "phone_fact_pack", {"p_tenant_id": str(tenant_id)})

    def price_facts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """The prices and ranges the shop saved itself ({items, ranges}), the only amounts a reply may say (migration 20261231998864)."""
        return self._rpc.object(token, "scheduler_price_reply_facts", {"p_tenant_id": str(tenant_id)})

    def assistant_switches(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """The main assistant's own row: `may_answer_prices` false when the owner turned prices off (Settings > Assistant; migration 20261231998819)."""
        return self._rpc.object(token, "call_sound_for_call", {"p_tenant_id": str(tenant_id)})

    def submit_price(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None) -> dict[str, Any]:
        """A reply with prices the customer asked for: the automatic-reply submit, after the database has checked that every amount is one the shop saved; anything else is refused (migration 20261231998864)."""
        return self._rpc.object(token, "scheduler_price_reply_submit", {"p_enquiry_id": str(enquiry_id), "p_text": text, "p_language": language, "p_gloss_en": gloss_en})

    def submit_location(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None) -> dict[str, Any]:
        """The fixed location reply: the same automatic-reply submit, except that the content flags ignore the workspace's OWN saved address and link (the database reads them; migration 20261231998680)."""
        return self._rpc.object(token, "scheduler_location_reply_submit", {"p_enquiry_id": str(enquiry_id), "p_text": text, "p_language": language, "p_gloss_en": gloss_en})

    def shop_place(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """The shop's name, town, street address, saved Google Maps link and the assistant's hours, for the fixed location reply (migration 20261231998680; the scheduler account, one workspace)."""
        return self._rpc.object(token, "scheduler_shop_place", {"p_tenant_id": str(tenant_id)})

    def keep_questions(self, token: str, tenant_id: uuid.UUID, enquiry_id: uuid.UUID, items: list[dict[str, str]]) -> None:
        """The questions of this message that had no answer (migration 20261231998830), for the shop to answer once."""
        self._rpc.call(token, "unanswered_question_record", {"p_tenant_id": str(tenant_id), "p_source": "whatsapp", "p_source_id": str(enquiry_id), "p_items": items})

    def notes(self, token: str, tenant_id: uuid.UUID) -> str:
        """The owner's notes about the business (job EB), for the workspace this message belongs to; empty when there are none."""
        result = self._rpc.call(token, "scheduler_assistant_context", {"p_tenant_id": str(tenant_id)})
        return result if isinstance(result, str) else ""


    def employee(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any] | None:
        """The AI employee that answers this workspace's WhatsApp (an employee that is on and has the WhatsApp responsibility, the default one first); None when NOBODY does (WhatsApp is optional) or when it cannot be read."""
        out = self._rpc.call(token, "employee_for_channel", {"p_tenant_id": str(tenant_id), "p_channel": "whatsapp"})
        return out if isinstance(out, dict) else None

    def note(self, token: str, enquiry_id: uuid.UUID, promise: bool, kind: str | None, item: str | None, needed_by: str | None, product: str | None) -> dict[str, Any]:
        """After a reply (owner, 16 Nov 2026): the promise it made (Today's open items), the day the customer named, the product they asked about."""
        return self._rpc.object(token, "scheduler_auto_reply_note", {"p_enquiry_id": str(enquiry_id), "p_promise": promise, "p_kind": kind, "p_item": item, "p_needed_by": needed_by, "p_product": product})

    def offer_slots(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, language: str, visit: uuid.UUID | None) -> dict[str, Any]:
        return self._rpc.object(token, "appointment_offer_slots", {"p_tenant_id": str(tenant), "p_lead_id": str(lead), "p_language": language, "p_days": OFFER_DAYS, "p_visit_id": str(visit) if visit else None})

    def book_choice(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, choice: int, visit_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "appointment_book_choice", {"p_tenant_id": str(tenant), "p_lead_id": str(lead), "p_choice": choice, "p_visit_id": str(visit_id)})

    def visit_wish(self, token: str, enquiry: uuid.UUID, wish: str, choice: int | None = None) -> dict[str, Any]:
        """Which visit this message is about; a clear cancel is carried out, once per message (migration 20261231998848)."""
        return self._rpc.object(token, "scheduler_visit_wish", {"p_enquiry_id": str(enquiry), "p_wish": wish, "p_choice": choice})

    def next_visit(self, token: str, tenant: uuid.UUID, lead: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "appointment_next_for_customer", {"p_tenant_id": str(tenant), "p_lead_id": str(lead)})


class AutoReplySwitch(Protocol):
    """The Owner's switch (any member reads it): public.auto_reply_get / auto_reply_set."""

    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def set(self, token: str, tenant_id: uuid.UUID, enabled: bool) -> dict[str, Any]: ...


class PostgrestAutoReplySwitch:
    def __init__(self, rest_url: str, anon_key: str, *, rpc: RpcClient | None = None) -> None:
        self._rpc = rpc or RpcClient(rest_url, anon_key, {})

    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "auto_reply_get", {"p_tenant_id": str(tenant_id)})

    def set(self, token: str, tenant_id: uuid.UUID, enabled: bool) -> dict[str, Any]:
        return self._rpc.object(token, "auto_reply_set", {"p_tenant_id": str(tenant_id), "p_enabled": enabled})
