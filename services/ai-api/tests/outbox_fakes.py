"""An in-memory OutboxRepository for the HTTP tests (job AT). It records every call with the caller's token and answers from rows the test planted; it decides NOTHING (the policy is the
database's, tested in pgTAP 76 and tests/integration/test_outbox_*.py)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from app.outbox.errors import CustomerStoppedError, OutboxStateError

T1 = "2026-10-10T10:00:00+00:00"


def message_row(message_id: uuid.UUID | str, **over: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": str(message_id),
        "lead_id": "33333333-3333-4333-8333-333333333333",
        "contact_id": "44444444-4444-4444-8444-444444444444",
        "channel": "whatsapp",
        "body": "Thank you for writing to us.",
        "language": "en",
        "category": "reply_to_inbound",
        "source": "owner",
        "status": "queued",
        "reason": "auto_allowed",
        "flags": [],
        "model_flagged": False,
        "uncertain": False,
        "disclosure_added": False,
        "scheduled_for": T1,
        "created_at": T1,
        "edited_at": None,
        "decided_at": None,
        "sent_at": None,
        "failure_code": None,
        "lead": {"company": {"name": "Synthetic Silks", "city": "Hyderabad"}},
    }
    row.update(over)
    return row


def call_row(request_id: uuid.UUID | str, **over: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": str(request_id),
        "lead_id": "33333333-3333-4333-8333-333333333333",
        "contact_id": "44444444-4444-4444-8444-444444444444",
        "reason": "The customer asked for a call",
        "script_draft": "Hello, this is the shop.",
        "language": "en",
        "status": "requested",
        "created_at": T1,
        "decided_at": None,
        "decision_note": None,
        "lead": {"company": {"name": "Synthetic Silks", "city": "Hyderabad"}},
    }
    row.update(over)
    return row


class FakeOutbox:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, Any]]] = []  # (function, token, args)
        self.messages: dict[str, dict[str, Any]] = {}
        self.calls_rows: dict[str, dict[str, Any]] = {}
        self.claims: list[dict[str, Any]] = []
        self.raise_next: Exception | None = None
        self.submit_answer: dict[str, Any] = {"replayed": False}
        self.settings: dict[str, Any] = {
            "platform_switch_on": True,
            "auto_send_enabled": False,
            "per_customer_daily_limit": 3,
            "quiet_hours_start": 21,
            "quiet_hours_end": 9,
        }
        self.events: list[dict[str, Any]] = []
        self.night_until: str | None = None
        self.stopped: dict[str, str] = {}   # message id -> why it cannot go at its time (public.outbox_outlook)
        self.people: dict[str, str] = {}
        self.summary_answer: dict[str, Any] = {
            "waiting": 0,
            "scheduled": 0,
            "sent": 0,
            "blocked": 0,
            "due_now": 0,
            "held_for_later": 0,
        }
        self.filtered_rows: list[dict[str, Any]] = []
        self.templates: list[dict[str, Any]] = []
        self.queued: dict[str, Any] | None = None
        self.hello: dict[str, Any] | Exception = {"next": {"text": "Hi, you contacted the shop. Reply here to continue.", "language": "en", "needs_approval": False}, "why_not": None, "last": None}
        self.consent_info: dict[str, Any] = {"lead_id": "x", "contact_id": "y", "customer": "Kalyani Gowda", "whatsapp_consent": "unknown", "stopped": False, "has_number": True, "language": "en", "window_open": True, "template_id": None}

        self.media: list[dict[str, Any]] = []   # rows of outbox_message_media: tenant_id, message_id, position, photo

    def message_media(self, token: str, tenant_id: uuid.UUID, message_ids: list[uuid.UUID]) -> list[dict[str, Any]]:
        self._log("message_media", token, {"tenant_id": str(tenant_id), "message_ids": [str(m) for m in message_ids]})
        wanted = {str(m) for m in message_ids}
        return [{k: v for k, v in m.items() if k != "tenant_id"} for m in self.media if m["tenant_id"] == str(tenant_id) and m["message_id"] in wanted]

    def _log(self, name: str, token: str, args: dict[str, Any]) -> None:
        self.calls.append((name, token, args))
        if self.raise_next is not None:
            error, self.raise_next = self.raise_next, None
            raise error

    def names(self) -> list[str]:
        return [c[0] for c in self.calls]

    # writes
    def template_send(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._log("conversation_template_send", token, args)
        mid = args["p_message_id"]
        self.messages.setdefault(mid, message_row(mid, body="Hello Kavitha, this is a reminder from Synthetic Silks.", language="en", category="visit", lead_id=args["p_lead_id"]))
        return self.submit_answer

    def queued_create(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._log("queued_reply_create", token, args)
        self.queued = {"id": "99999999-9999-4999-8999-999999999991", "text": args["p_text"], "language": "en", "status": "waiting_for_reply", "queued_at": "2026-11-20T10:00:00+00:00", "expires_at": "2026-11-27T10:00:00+00:00", "continue_chat": "sent", "send_at": None, "sent_at": None, "failure_code": None}
        return dict(self.queued)

    def queued_get(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]:
        self._log("queued_reply_get", token, {"tenant": str(tenant_id), "lead": str(lead_id)})
        return {"queued": dict(self.queued) if self.queued else None}

    def queued_hello(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]:
        self._log("queued_reply_hello", token, {"tenant": str(tenant_id), "lead": str(lead_id)})
        if isinstance(self.hello, Exception):
            raise self.hello
        return dict(self.hello)

    def queued_hello_again(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._log("queued_reply_hello_again", token, args)
        self.hello = {"next": None, "why_not": "already", "last": {"text": "Hi", "status": "sending"}}
        return dict(self.queued or {})

    def queued_cancel(self, token: str, tenant_id: uuid.UUID, queued_id: uuid.UUID) -> dict[str, Any]:
        self._log("queued_reply_cancel", token, {"tenant": str(tenant_id), "id": str(queued_id)})
        self.queued = None
        return {"id": str(queued_id), "status": "cancelled"}

    def queued_attention(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        self._log("queued_reply_attention", token, {"tenant": str(tenant_id)})
        return [dict(self.queued, status="expired", lead_id="cccccccc-cccc-4ccc-8ccc-ccccccccccc1")] if self.queued else []

    def consent_ask_info(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]:
        self._log("consent_ask_info", token, {"tenant": str(tenant_id), "lead": str(lead_id)})
        return dict(self.consent_info)

    def conversation_templates(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> list[dict[str, Any]]:
        self._log("conversation_templates", token, {"tenant": str(tenant_id), "lead": str(lead_id)})
        return list(self.templates)

    def submit(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._log("outbox_submit", token, args)
        mid = args["p_message_id"]
        self.messages.setdefault(
            mid,
            message_row(
                mid,
                body=args["p_body"],
                language=args["p_language"],
                category=args["p_category"],
                lead_id=args["p_lead_id"],
            ),
        )
        return self.submit_answer

    def edit(
        self,
        token: str,
        tenant_id: uuid.UUID,
        message_id: uuid.UUID,
        text: str,
        gloss_en: str | None = None,
    ) -> dict[str, Any]:
        self._log(
            "outbox_edit",
            token,
            {"tenant": str(tenant_id), "id": str(message_id), "text": text, "gloss_en": gloss_en},
        )
        self.messages[str(message_id)]["body"] = text
        self.messages[str(message_id)]["gloss_en"] = gloss_en
        return {}

    def approve_said(
        self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID, hold_seconds: int
    ) -> dict[str, Any]:
        self._log("outbox_approve_said", token, {"tenant": str(tenant_id), "id": str(message_id), "hold": hold_seconds})
        row = self.messages[str(message_id)]
        row["status"], row["reason"] = "queued", "owner_approved"
        return {}

    def unsend_said(
        self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID
    ) -> dict[str, Any]:
        self._log("outbox_unsend_said", token, {"tenant": str(tenant_id), "id": str(message_id)})
        row = self.messages[str(message_id)]
        row["status"], row["reason"] = "blocked", "owner_rejected"
        return {}

    def send_now(self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID) -> dict[str, Any]:
        self._log("outbox_send_now", token, {"tenant": str(tenant_id), "id": str(message_id)})
        row = self.messages[str(message_id)]
        if row["status"] in ("sent", "failed") or (row["status"] == "blocked" and row["reason"] != "owner_rejected"):
            return {"status": row["status"], "replayed": True}
        if row["status"] != "queued":
            raise OutboxStateError("SM501")
        row["scheduled_for"] = self.night_until
        return {"status": "queued", "scheduled_for": self.night_until, "replayed": False}

    def quiet_until(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._log("outbox_quiet_until", token, {"tenant": str(tenant_id)})
        return {"goes_at": self.night_until, "stopped": "billing" if "billing" in self.stopped.values() else None}

    def outlook(self, token: str, tenant_id: uuid.UUID, message_ids: list[uuid.UUID]) -> dict[str, str]:
        return {str(m): self.stopped[str(m)] for m in message_ids if str(m) in self.stopped}

    def recent(self, token: str, tenant_id: uuid.UUID, limit: int) -> list[dict[str, Any]]:
        self._log("recent", token, {"tenant": str(tenant_id), "limit": limit})
        return list(reversed(self.messages.values()))[:limit]

    def decide(
        self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID, decision: str
    ) -> dict[str, Any]:
        self._log(
            "outbox_decide",
            token,
            {"tenant": str(tenant_id), "id": str(message_id), "decision": decision},
        )
        row = self.messages[str(message_id)]
        row["status"], row["reason"] = (
            ("queued", "owner_approved") if decision == "approve" else ("blocked", "owner_rejected")
        )
        return {}

    def mark_sent(
        self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID
    ) -> dict[str, Any]:
        self._log("outbox_mark_sent", token, {"tenant": str(tenant_id), "id": str(message_id)})
        row = self.messages[str(message_id)]
        if row.get("adapter") == "manual" and row["status"] == "sent":
            return {"replayed": True}
        if row["status"] != "queued" or row.get("in_flight"):
            raise OutboxStateError("SM501")
        row["status"], row["adapter"] = "sent", "manual"
        return {"replayed": False}

    def claim_due(self, token: str, tenant_id: uuid.UUID, limit: int) -> list[dict[str, Any]]:
        self._log("outbox_claim_due", token, {"tenant": str(tenant_id), "limit": limit})
        out, self.claims = self.claims, []
        return out

    def mark(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._log("outbox_mark", token, args)
        row = self.messages.get(args["p_message_id"])
        if row is not None:
            row["status"] = args["p_outcome"]
        return {}

    def set_settings(
        self,
        token: str,
        tenant_id: uuid.UUID,
        auto_send_enabled: bool,
        limit: int | None,
        quiet_start: int | None = None,
        quiet_end: int | None = None,
    ) -> dict[str, Any]:
        self._log(
            "outbox_set_settings",
            token,
            {"auto": auto_send_enabled, "limit": limit, "start": quiet_start, "end": quiet_end},
        )
        self.settings.update(auto_send_enabled=auto_send_enabled, per_customer_daily_limit=limit)
        if quiet_start is not None:
            self.settings["quiet_hours_start"] = quiet_start
        if quiet_end is not None:
            self.settings["quiet_hours_end"] = quiet_end
        return {}

    def create_call(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._log("call_request_create", token, args)
        rid = args["p_request_id"]
        self.calls_rows.setdefault(
            rid,
            call_row(
                rid,
                reason=args["p_reason"],
                script_draft=args["p_script_draft"],
                language=args["p_language"],
            ),
        )
        return {"replayed": False}

    def decide_call(
        self,
        token: str,
        tenant_id: uuid.UUID,
        request_id: uuid.UUID,
        decision: str,
        note: str | None,
    ) -> dict[str, Any]:
        self._log(
            "call_request_decide",
            token,
            {"id": str(request_id), "decision": decision, "note": note},
        )
        row = self.calls_rows[str(request_id)]
        row["status"] = "approved" if decision == "approve" else "rejected"
        row["decision_note"] = note
        return {}

    # reads
    def get_settings(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._log("outbox_settings_get", token, {})
        return dict(self.settings)

    def list_messages(
        self,
        token: str,
        tenant_id: uuid.UUID,
        *,
        status: str | None,
        lead_id: uuid.UUID | None,
        after: tuple[str, uuid.UUID] | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        self._log(
            "list_messages",
            token,
            {
                "status": status,
                "lead_id": str(lead_id) if lead_id else None,
                "after": after,
                "limit": limit,
            },
        )
        return [r for r in self.messages.values() if status is None or r["status"] == status][
            :limit
        ]

    def list_messages_filtered(
        self,
        token: str,
        tenant_id: uuid.UUID,
        *,
        tab: str | None,
        customer: str | None,
        date_from: date | None,
        date_to: date | None,
        after: tuple[str, uuid.UUID] | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        self._log(
            "outbox_list",
            token,
            {
                "tab": tab,
                "customer": customer,
                "from": date_from.isoformat() if date_from else None,
                "to": date_to.isoformat() if date_to else None,
                "after": after,
                "limit": limit,
            },
        )
        return self.filtered_rows[:limit]

    def summary(
        self,
        token: str,
        tenant_id: uuid.UUID,
        *,
        customer: str | None,
        date_from: date | None,
        date_to: date | None,
    ) -> dict[str, Any]:
        self._log(
            "outbox_summary",
            token,
            {
                "customer": customer,
                "from": date_from.isoformat() if date_from else None,
                "to": date_to.isoformat() if date_to else None,
            },
        )
        return dict(self.summary_answer)

    def list_events(
        self, token: str, tenant_id: uuid.UUID, message_ids: list[uuid.UUID]
    ) -> list[dict[str, Any]]:
        self._log("list_events", token, {"ids": [str(m) for m in message_ids]})
        return [e for e in self.events if e["message_id"] in {str(m) for m in message_ids}]

    def display_names(self, token: str, user_ids: list[uuid.UUID]) -> dict[str, str]:
        self._log("display_names", token, {"ids": [str(u) for u in user_ids]})
        return {u: n for u, n in self.people.items() if u in {str(i) for i in user_ids}}

    def get_message(
        self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID
    ) -> dict[str, Any] | None:
        self._log("get_message", token, {"id": str(message_id)})
        return self.messages.get(str(message_id))

    def list_calls(
        self,
        token: str,
        tenant_id: uuid.UUID,
        *,
        status: str | None,
        after: tuple[str, uuid.UUID] | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        self._log("list_calls", token, {"status": status, "limit": limit})
        return [r for r in self.calls_rows.values() if status is None or r["status"] == status][
            :limit
        ]

    def get_call(
        self, token: str, tenant_id: uuid.UUID, request_id: uuid.UUID
    ) -> dict[str, Any] | None:
        self._log("get_call", token, {"id": str(request_id)})
        return self.calls_rows.get(str(request_id))


__all__ = ["FakeOutbox", "message_row", "call_row", "OutboxStateError", "CustomerStoppedError"]
