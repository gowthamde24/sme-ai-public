"""An in-memory WhatsAppRepository for the tests of job BR: it records every call with its token, keeps small state (account, templates) and returns the answers the database would. The database rules
are pgTAP 85/86 (BR) and tests/integration/test_br_whatsapp.py."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.crm.repository import NotFoundError
from app.tenancy.repository import RepositoryError
from app.whatsapp.repository import WhatsAppStateError


class FakeWhatsAppRepo:
    referral_fails = False

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.tokens: list[str] = []
        self.account: dict[str, Any] | None = None
        self.templates: dict[str, dict[str, Any]] = {}
        self.thread_items: list[dict[str, Any]] = []   # what a chat's thread holds (empty: one customer message)
        self.inbound_outcomes: list[dict[str, Any]] = []  # answered in turn; empty = "stored"
        self.status_outcome: dict[str, Any] = {"outcome": "recorded"}
        self.fail: RepositoryError | None = None
        self.conversations: list[dict[str, Any]] = []
        self.read: list[str] = []
        self.connections: dict[uuid.UUID, dict[str, Any]] = {}   # what `wa_connection_for` answers, by connection id
        self.bound: dict[str, Any] | None = None   # what `wa_connection_bind_for` kept (None: nothing bound)
        self.bind_state_error = False

    def _note(self, name: str, token: str, args: Any = None) -> None:
        self.calls.append((name, args))
        self.tokens.append(token)
        if self.fail is not None:
            raise self.fail

    # the channel principal
    def account_for(self, token: str, phone_number_id: str) -> dict[str, Any] | None:
        self._note("account_for", token, phone_number_id)
        return {"tenant_id": "t", "coexistence": False}

    def ingest_inbound(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._note("ingest_inbound", token, args)
        if self.inbound_outcomes:
            return self.inbound_outcomes.pop(0)
        return {"outcome": "stored", "optout": args["p_optout"], "new_contact": True}

    def ingest_status(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._note("ingest_status", token, args)
        return dict(self.status_outcome)

    def ad_referral(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._note("ad_referral", token, args)
        if self.referral_fails:
            raise RuntimeError("data layer down")
        return {"outcome": "recorded"}

    def connection_for(self, token: str, connection_id: uuid.UUID) -> dict[str, Any] | None:
        self._note("connection_for", token, str(connection_id))
        return dict(self.connections[connection_id]) if connection_id in self.connections else None

    # people
    def account_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._note("account_get", token)
        return dict(self.account) if self.account else {"configured": False, "status": "none"}

    def account_save(self, token: str, tenant_id: uuid.UUID, args: dict[str, Any]) -> dict[str, Any]:
        self._note("account_save", token, args)
        self.account = {"configured": True, "waba_id": args["p_waba_id"], "phone_number_id": args["p_phone_number_id"], "display_phone": args["p_display_phone"], "coexistence": args["p_coexistence"],
                        "token_ref": args["p_token_ref"], "status": "pending"}  # fmt: skip
        return dict(self.account)

    def connection_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._note("connection_get", token)
        return dict(self.bound) if self.bound else {"configured": False}

    def connection_bind(self, token: str, tenant_id: uuid.UUID, args: dict[str, Any]) -> dict[str, Any]:
        self._note("connection_bind", token, args)
        if self.bind_state_error:
            raise WhatsAppStateError("SM621")
        self.bound = {"configured": True, "connection_id": str(uuid.uuid4()), "provider": args["p_provider"], "status": "pending", "waba_id": args["p_waba_id"], "phone_number_id": args["p_phone_number_id"],
                      "display_phone": args["p_display_phone"], "coexistence": args["p_coexistence"]}  # fmt: skip
        return dict(self.bound)

    def account_set_status(self, token: str, tenant_id: uuid.UUID, status: str) -> dict[str, Any]:
        self._note("account_set_status", token, status)
        if self.account is None:
            raise NotFoundError("23503")
        self.account["status"] = status
        return dict(self.account)

    def template_list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        self._note("template_list", token)
        return [dict(t) for t in self.templates.values()]

    def template_save(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._note("template_save", token, args)
        old = self.templates.get(args["p_id"])
        if old and old["status"] in ("approved", "submitted"):
            raise WhatsAppStateError("SM621")
        row = {"id": args["p_id"], "name": args["p_name"], "language": args["p_language"], "category": args["p_category"], "purpose": args["p_purpose"], "body": args["p_body"], "opt_out_label": args.get("p_opt_out_label"), "meta_name": args.get("p_meta_name"), "status": "draft"}
        self.templates[args["p_id"]] = row
        return dict(row)

    def template_set_status(self, token: str, tenant_id: uuid.UUID, template_id: uuid.UUID, status: str) -> dict[str, Any]:
        self._note("template_set_status", token, status)
        row = self.templates.get(str(template_id))
        if row is None:
            raise NotFoundError("23503")
        row["status"] = status
        return dict(row)

    def conversation_set_assistant(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, enabled: bool) -> dict[str, Any]:
        self._note("conversation_set_assistant", token, (str(lead_id), enabled))
        return {"lead_id": str(lead_id), "assistant_enabled": enabled}

    def conversation_set_done(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, done: bool) -> dict[str, Any]:
        self._note("conversation_set_done", token, (str(lead_id), done))
        return {"lead_id": str(lead_id), "done": done}

    def conversation_list(self, token: str, tenant_id: uuid.UUID, limit: int, before: datetime | None) -> list[dict[str, Any]]:
        self._note("conversation_list", token, (limit, before))
        return self.conversations[:limit]

    def conversation_thread(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, limit: int, before: datetime | None) -> dict[str, Any]:
        self._note("conversation_thread", token, (str(lead_id), limit))
        return {"lead_id": str(lead_id), "items": list(self.thread_items) or [{"direction": "in", "id": "e1", "at": "2026-10-05T10:00:00+00:00", "text": "hello"}], "window_open": True}

    def conversation_mark_read(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> None:
        self._note("conversation_mark_read", token)
        self.read.append(str(lead_id))
