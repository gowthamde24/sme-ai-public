"""Outbox data access behind an interface (Supabase PostgREST today). Same discipline as the follow-up adapter: every call carries the CALLER's JWT and the public anon key, so RLS decides what is
visible (Owner, Admin and Sales read the outbox and call requests; a Viewer reads none) and every write is a SECURITY DEFINER function (outbox_submit, outbox_edit, outbox_decide,
outbox_claim_due, outbox_mark, outbox_set_settings, call_request_create, call_request_decide). Failures are classified by SQLSTATE only; data-layer text is never returned or logged.

The one place a phone number crosses this module is the answer of `outbox_claim_due` (the adapter needs it); it is handed on in memory and never logged."""

from __future__ import annotations

import logging
import uuid
from datetime import date
from typing import Any, Protocol

import httpx

from app.crm.repository import classify_error
from app.outbox.errors import ComposerRefused, CustomerStoppedError, OutboxStateError
from app.tenancy.repository import MfaRequired, UpstreamError

logger = logging.getLogger("app.outbox.repository")

MESSAGE_COLUMNS = (
    "id,lead_id,contact_id,channel,body,language,category,source,status,reason,flags,model_flagged,uncertain,disclosure_added,"
    "scheduled_for,created_at,edited_at,decided_at,sent_at,failure_code,keep_record,gloss_en,contact:contacts(full_name,phone),lead:leads(company:companies(name,city)),"
    "media:outbox_message_media(photo_id,position,photo:catalogue_photos(bucket,thumb_path))"
)
CALL_COLUMNS = "id,lead_id,contact_id,reason,script_draft,language,status,created_at,decided_at,decision_note,contact:contacts(full_name,phone),lead:leads(company:companies(name,city))"


class OutboxRepository(Protocol):
    # writes (definer functions only)
    def submit(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def template_send(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def conversation_templates(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> list[dict[str, Any]]: ...
    def queued_create(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def queued_get(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]: ...
    def queued_hello(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]: ...
    def queued_hello_again(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def queued_cancel(self, token: str, tenant_id: uuid.UUID, queued_id: uuid.UUID) -> dict[str, Any]: ...
    def queued_attention(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]: ...
    def consent_ask_info(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]: ...
    def edit(
        self,
        token: str,
        tenant_id: uuid.UUID,
        message_id: uuid.UUID,
        text: str,
        gloss_en: str | None = None,
    ) -> dict[str, Any]: ...
    def decide(
        self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID, decision: str
    ) -> dict[str, Any]: ...
    def mark_sent(
        self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID
    ) -> dict[str, Any]: ...
    def approve_said(
        self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID, hold_seconds: int
    ) -> dict[str, Any]: ...
    def unsend_said(
        self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID
    ) -> dict[str, Any]: ...
    def send_now(self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID) -> dict[str, Any]: ...
    def quiet_until(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def outlook(self, token: str, tenant_id: uuid.UUID, message_ids: list[uuid.UUID]) -> dict[str, str]: ...
    def recent(self, token: str, tenant_id: uuid.UUID, limit: int) -> list[dict[str, Any]]: ...
    def claim_due(self, token: str, tenant_id: uuid.UUID, limit: int) -> list[dict[str, Any]]: ...
    def mark(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def set_settings(
        self,
        token: str,
        tenant_id: uuid.UUID,
        auto_send_enabled: bool,
        limit: int | None,   # None: no limit
        quiet_start: int | None = None,
        quiet_end: int | None = None,
    ) -> dict[str, Any]: ...
    def create_call(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def decide_call(
        self,
        token: str,
        tenant_id: uuid.UUID,
        request_id: uuid.UUID,
        decision: str,
        note: str | None,
    ) -> dict[str, Any]: ...

    # reads
    def get_settings(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def list_messages(
        self,
        token: str,
        tenant_id: uuid.UUID,
        *,
        status: str | None,
        lead_id: uuid.UUID | None,
        after: tuple[str, uuid.UUID] | None,
        limit: int,
    ) -> list[dict[str, Any]]: ...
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
    ) -> list[dict[str, Any]]: ...
    def summary(
        self,
        token: str,
        tenant_id: uuid.UUID,
        *,
        customer: str | None,
        date_from: date | None,
        date_to: date | None,
    ) -> dict[str, Any]: ...
    def list_events(
        self, token: str, tenant_id: uuid.UUID, message_ids: list[uuid.UUID]
    ) -> list[dict[str, Any]]: ...
    def message_media(self, token: str, tenant_id: uuid.UUID, message_ids: list[uuid.UUID]) -> list[dict[str, Any]]: ...
    def display_names(self, token: str, user_ids: list[uuid.UUID]) -> dict[str, str]: ...
    def get_message(
        self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID
    ) -> dict[str, Any] | None: ...
    def list_calls(
        self,
        token: str,
        tenant_id: uuid.UUID,
        *,
        status: str | None,
        after: tuple[str, uuid.UUID] | None,
        limit: int,
    ) -> list[dict[str, Any]]: ...
    def get_call(
        self, token: str, tenant_id: uuid.UUID, request_id: uuid.UUID
    ) -> dict[str, Any] | None: ...


class PostgrestOutboxRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: httpx.Client | None = None) -> None:
        self._anon_key = anon_key
        self._client = client or httpx.Client(
            base_url=rest_url, timeout=httpx.Timeout(10.0, connect=5.0)
        )

    def close(self) -> None:
        self._client.close()

    def _send(
        self,
        method: str,
        path: str,
        token: str,
        *,
        params: dict[str, str] | None = None,
        json: Any = None,
    ) -> Any:
        headers = {
            "apikey": self._anon_key,
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
        try:
            response = self._client.request(method, path, params=params, json=json, headers=headers)
        except httpx.HTTPError as exc:
            logger.error("outbox data layer unreachable: %s", exc.__class__.__name__)
            raise UpstreamError("data layer unreachable") from None
        if response.is_success:
            try:
                return response.json()
            except ValueError:
                raise UpstreamError("data layer returned a non-JSON body") from None
        try:
            body = response.json()
        except ValueError:
            body = None
        raise self._classify(response.status_code, body)

    @staticmethod
    def _classify(status: int, body: Any) -> Exception:
        code = str(body.get("code", "")) if isinstance(body, dict) else ""
        if code == "SM501":
            return OutboxStateError(code)
        if code == "SM502":
            return CustomerStoppedError(code)
        if code == "SM306":
            return MfaRequired(code)
        if code in ("SM990", "SM991", "SM992", "SM993", "SM994", "SM995", "SM996", "SM997", "SM998"):
            return ComposerRefused(code)
        return classify_error(status, body)

    def _rows(self, path: str, token: str, params: dict[str, str]) -> list[dict[str, Any]]:
        rows = self._send("GET", path, token, params=params)
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            raise UpstreamError("unexpected list shape")
        return rows

    def _rpc(self, token: str, function: str, args: dict[str, Any]) -> Any:
        return self._send("POST", f"/rpc/{function}", token, json=args)

    def _rpc_object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        result = self._rpc(token, function, args)
        if not isinstance(result, dict):
            raise UpstreamError("unexpected function result")
        return result

    # ------------------------------------------------------------------ writes
    def submit(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._rpc_object(token, "outbox_submit", args)

    def template_send(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        """A template a person picked in a chat whose 24-hour window is closed (migration 20261231978600): its filled-in words go through the outbox like any message."""
        return self._rpc_object(token, "conversation_template_send", args)

    def consent_ask_info(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]:
        """What the draft of the consent ask needs for this lead's contact (migration 20261231982300): reads only."""
        return self._rpc_object(token, "consent_ask_info", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id)})

    def queued_create(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        """What the owner typed while the 24-hour window is closed (migration 20261231985700): the hello goes, the text waits for the customer's reply."""
        return self._rpc_object(token, "queued_reply_create", args)

    def queued_get(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc_object(token, "queued_reply_get", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id)})

    def queued_hello(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]:
        """The hello that would go first and what became of the latest one (migration 20261231998802)."""
        return self._rpc_object(token, "queued_reply_hello", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id), "p_more": True})

    def queued_hello_again(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        """A new hello for a message that waits (migration 20261231998843)."""
        return self._rpc_object(token, "queued_reply_hello_again", args)

    def queued_cancel(self, token: str, tenant_id: uuid.UUID, queued_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc_object(token, "queued_reply_cancel", {"p_tenant_id": str(tenant_id), "p_id": str(queued_id)})

    def queued_attention(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        rows = self._rpc(token, "queued_reply_attention", {"p_tenant_id": str(tenant_id)})
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            raise UpstreamError("unexpected list shape")
        return rows

    def conversation_templates(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> list[dict[str, Any]]:
        rows = self._rpc(token, "conversation_templates", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id)})
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            raise UpstreamError("unexpected list shape")
        return rows

    def edit(
        self,
        token: str,
        tenant_id: uuid.UUID,
        message_id: uuid.UUID,
        text: str,
        gloss_en: str | None = None,
    ) -> dict[str, Any]:
        return self._rpc_object(
            token,
            "outbox_edit",
            {
                "p_tenant_id": str(tenant_id),
                "p_message_id": str(message_id),
                "p_body": text,
                "p_gloss_en": gloss_en,
            },
        )

    def mark_sent(
        self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID
    ) -> dict[str, Any]:
        return self._rpc_object(
            token,
            "outbox_mark_sent",
            {"p_tenant_id": str(tenant_id), "p_message_id": str(message_id)},
        )

    def approve_said(
        self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID, hold_seconds: int
    ) -> dict[str, Any]:
        """The Owner's own instruction in the chat approves a message of the assistant (migration 20261231840000): no second factor, queued after the grace window."""
        return self._rpc_object(
            token,
            "outbox_approve_said",
            {"p_tenant_id": str(tenant_id), "p_message_id": str(message_id), "p_hold_seconds": hold_seconds},
        )

    def unsend_said(
        self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID
    ) -> dict[str, Any]:
        return self._rpc_object(
            token, "outbox_unsend_said", {"p_tenant_id": str(tenant_id), "p_message_id": str(message_id)}
        )

    def send_now(self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID) -> dict[str, Any]:
        """Makes an approved message due now, or by night leaves it for the morning (migration 20261231998825). It hands nothing over: the claim does, to one dispatcher only."""
        return self._rpc_object(token, "outbox_send_now", {"p_tenant_id": str(tenant_id), "p_message_id": str(message_id)})

    def quiet_until(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """`goes_at`: the end of the quiet hours this business is in, or null by day; `stopped`: "billing" when its plan lets no message go, else null."""
        return self._rpc_object(token, "outbox_quiet_until", {"p_tenant_id": str(tenant_id)})

    def outlook(self, token: str, tenant_id: uuid.UUID, message_ids: list[uuid.UUID]) -> dict[str, str]:
        """Which of these waiting messages cannot go at their time, and why (billing, template_required, window_closed). One that can go is not in it."""
        if not message_ids:
            return {}
        found = self._rpc_object(token, "outbox_outlook", {"p_tenant_id": str(tenant_id), "p_ids": [str(m) for m in message_ids]})
        return {str(k): str(v) for k, v in found.items()}

    def recent(self, token: str, tenant_id: uuid.UUID, limit: int) -> list[dict[str, Any]]:
        """The newest messages the assistant or a person made (never the automatic ones), with the person's name: what "did it go?" is about."""
        return self._rows(
            "/outbox_messages",
            token,
            {
                "select": "id,contact_id,status,reason,scheduled_for,claimed_at,sent_at,failure_code,body,created_at,contact:contacts(full_name)",
                "tenant_id": f"eq.{tenant_id}",
                "source": "in.(assistant,owner)",
                "order": "created_at.desc,id.desc",
                "limit": str(limit),
            },
        )

    def decide(
        self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID, decision: str
    ) -> dict[str, Any]:
        return self._rpc_object(
            token,
            "outbox_decide",
            {
                "p_tenant_id": str(tenant_id),
                "p_message_id": str(message_id),
                "p_decision": decision,
            },
        )

    def claim_due(self, token: str, tenant_id: uuid.UUID, limit: int) -> list[dict[str, Any]]:
        result = self._rpc(
            token, "outbox_claim_due", {"p_tenant_id": str(tenant_id), "p_limit": limit}
        )
        if not isinstance(result, list) or any(not isinstance(r, dict) for r in result):
            raise UpstreamError("unexpected claim shape")
        return result

    def mark(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._rpc_object(token, "outbox_mark", args)

    def set_settings(
        self,
        token: str,
        tenant_id: uuid.UUID,
        auto_send_enabled: bool,
        limit: int | None,   # None: no limit
        quiet_start: int | None = None,
        quiet_end: int | None = None,
    ) -> dict[str, Any]:
        return self._rpc_object(
            token,
            "outbox_set_settings",
            {
                "p_tenant_id": str(tenant_id),
                "p_auto_send_enabled": auto_send_enabled,
                "p_per_customer_daily_limit": limit,
                "p_quiet_start": quiet_start,
                "p_quiet_end": quiet_end,
            },
        )

    def create_call(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._rpc_object(token, "call_request_create", args)

    def decide_call(
        self,
        token: str,
        tenant_id: uuid.UUID,
        request_id: uuid.UUID,
        decision: str,
        note: str | None,
    ) -> dict[str, Any]:
        return self._rpc_object(
            token,
            "call_request_decide",
            {
                "p_tenant_id": str(tenant_id),
                "p_request_id": str(request_id),
                "p_decision": decision,
                "p_note": note,
            },
        )

    # ------------------------------------------------------------------ reads
    def get_settings(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc_object(token, "outbox_settings_get", {"p_tenant_id": str(tenant_id)})

    @staticmethod
    def _keyset(params: dict[str, str], after: tuple[str, uuid.UUID] | None) -> None:
        if after is not None:
            stamp, row_id = after
            params["or"] = f"(created_at.lt.{stamp},and(created_at.eq.{stamp},id.lt.{row_id}))"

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
        params = {
            "select": MESSAGE_COLUMNS,
            "tenant_id": f"eq.{tenant_id}",
            "order": "created_at.desc,id.desc",
            "limit": str(limit),
        }
        if status is not None:
            params["status"] = f"eq.{status}"
        if lead_id is not None:
            params["lead_id"] = f"eq.{lead_id}"
        self._keyset(params, after)
        return self._rows("/outbox_messages", token, params)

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
        """The log for a tab / customer / date range: the database picks the ids (a page, newest first, by (created_at, id)), then the rows are read with the usual embed, in that order."""
        args: dict[str, Any] = {
            "p_tenant_id": str(tenant_id),
            "p_tab": tab,
            "p_q": customer,
            "p_from": date_from.isoformat() if date_from else None,
            "p_to": date_to.isoformat() if date_to else None,
            "p_limit": limit,
            "p_after_created_at": after[0] if after else None,
            "p_after_id": str(after[1]) if after else None,
        }
        page = self._rpc(token, "outbox_list", args)
        if not isinstance(page, list) or any(
            not isinstance(e, dict) or "id" not in e for e in page
        ):
            raise UpstreamError("unexpected list shape")
        ids = [str(e["id"]) for e in page]
        if not ids:
            return []
        rows = self._rows(
            "/outbox_messages",
            token,
            {
                "select": MESSAGE_COLUMNS,
                "tenant_id": f"eq.{tenant_id}",
                "id": f"in.({','.join(ids)})",
            },
        )
        order = {i: n for n, i in enumerate(ids)}
        rows.sort(key=lambda r: order.get(str(r["id"]), len(order)))
        return rows

    def summary(
        self,
        token: str,
        tenant_id: uuid.UUID,
        *,
        customer: str | None,
        date_from: date | None,
        date_to: date | None,
    ) -> dict[str, Any]:
        return self._rpc_object(
            token,
            "outbox_summary",
            {
                "p_tenant_id": str(tenant_id),
                "p_q": customer,
                "p_from": date_from.isoformat() if date_from else None,
                "p_to": date_to.isoformat() if date_to else None,
            },
        )

    def list_events(
        self, token: str, tenant_id: uuid.UUID, message_ids: list[uuid.UUID]
    ) -> list[dict[str, Any]]:
        if not message_ids:
            return []
        return self._rows(
            "/outbox_events",
            token,
            {
                "select": "message_id,kind,reason,at,actor_kind,actor_user_id",
                "tenant_id": f"eq.{tenant_id}",
                "message_id": f"in.({','.join(str(m) for m in message_ids)})",
                "order": "seq.asc",
            },
        )

    def message_media(self, token: str, tenant_id: uuid.UUID, message_ids: list[uuid.UUID]) -> list[dict[str, Any]]:
        """The catalogue photos these messages carry, in order (for the chat thread): message_id, position and the photo's place in the private bucket. Row-level security: Owner, Admin and Sales of this business. Nothing for a customer whose record was erased."""
        if not message_ids:
            return []
        return self._rows(
            "/outbox_message_media",
            token,
            {
                "select": "message_id,position,photo:catalogue_photos(bucket,path,thumb_path),outbox_messages!inner(contacts!inner(id))",
                "outbox_messages.contacts.erased_at": "is.null",
                "tenant_id": f"eq.{tenant_id}",
                "message_id": f"in.({','.join(str(m) for m in message_ids)})",
                "order": "position.asc",
            },
        )

    def people(self, token: str, tenant_id: uuid.UUID, kind: str, ids: list[uuid.UUID]) -> dict[str, dict[str, Any]]:
        """The person behind each message, call request or lead (`kind` = outbox_message, call_request, lead): id -> {full_name, phone}. Row-level security decides. For the name on a screen only (app.display_name.person_title), never for a log or an event."""
        table = {"outbox_message": "/outbox_messages", "call_request": "/call_requests", "lead": "/leads"}.get(kind)
        if table is None or not ids:
            return {}
        asked = {"tenant_id": f"eq.{tenant_id}", "id": f"in.({','.join(str(i) for i in ids[:100])})"}
        of = {str(r["id"]): str(r["contact_id"]) for r in self._rows(table, token, {"select": "id,contact_id", **asked}) if r.get("contact_id")}
        if not of:
            return {}
        rows = self._rows("/contacts", token, {"select": "id,full_name,phone", "tenant_id": f"eq.{tenant_id}", "id": f"in.({','.join(sorted(set(of.values())))})"})
        found = {str(r["id"]): r for r in rows}
        return {i: found[c] for i, c in of.items() if c in found}

    def display_names(self, token: str, user_ids: list[uuid.UUID]) -> dict[str, str]:
        """user id -> display name, for the people the caller shares a business with (the database shows no one else). A missing name is simply absent."""
        if not user_ids:
            return {}
        rows = self._rows(
            "/users",
            token,
            {"select": "id,display_name", "id": f"in.({','.join(str(u) for u in user_ids)})"},
        )
        return {
            str(r["id"]): str(r["display_name"])
            for r in rows
            if isinstance(r.get("display_name"), str) and r["display_name"]
        }

    def get_message(
        self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID
    ) -> dict[str, Any] | None:
        rows = self._rows(
            "/outbox_messages",
            token,
            {
                "select": MESSAGE_COLUMNS,
                "tenant_id": f"eq.{tenant_id}",
                "id": f"eq.{message_id}",
                "limit": "1",
            },
        )
        return rows[0] if rows else None

    def list_calls(
        self,
        token: str,
        tenant_id: uuid.UUID,
        *,
        status: str | None,
        after: tuple[str, uuid.UUID] | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        params = {
            "select": CALL_COLUMNS,
            "tenant_id": f"eq.{tenant_id}",
            "order": "created_at.desc,id.desc",
            "limit": str(limit),
        }
        if status is not None:
            params["status"] = f"eq.{status}"
        self._keyset(params, after)
        return self._rows("/call_requests", token, params)

    def get_call(
        self, token: str, tenant_id: uuid.UUID, request_id: uuid.UUID
    ) -> dict[str, Any] | None:
        rows = self._rows(
            "/call_requests",
            token,
            {
                "select": CALL_COLUMNS,
                "tenant_id": f"eq.{tenant_id}",
                "id": f"eq.{request_id}",
                "limit": "1",
            },
        )
        return rows[0] if rows else None
