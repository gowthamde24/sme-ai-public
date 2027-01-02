"""WhatsApp data access behind an interface (Supabase PostgREST today). Two kinds of caller, each with its OWN token:

  * the CHANNEL PRINCIPAL (the account the API signs in as to hand a webhook to the database): `account_for`, `ingest_inbound`, `ingest_status`. It belongs to no workspace and reads no table.
  * a person (Owner, Admin, Sales): the account, the templates and the conversations.

Failures are classified by SQLSTATE only; data-layer text is never returned or logged."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any, Protocol

import httpx

from app.crm.repository import NotFoundError, classify_error
from app.server_calls import user_of
from app.tenancy.repository import MfaRequired, RepositoryError, UpstreamError

logger = logging.getLogger("app.whatsapp.repository")


class NoNumberToIgnoreError(RepositoryError):
    """SM632: Meta gave this person no number (a WhatsApp username), so "Not a customer" cannot ignore them yet (migration 20261231998730)."""


class HasBusinessRecordsError(RepositoryError):
    """SM631: this person has orders, quotes or money records; "Not a customer" does not remove them (migration 20261231998730)."""


class KeyNotRecordedError(RepositoryError):
    """SM221: a key of a contact with this number could not be recorded, so "Not a customer" was refused and nothing was done (409 erasure_key_missing, with its own sentence: this
    screen has no "erase without a key")."""


class WhatsAppStateError(RepositoryError):
    """SM621: not in a state that allows this (for example editing a template that is under review)."""


class WhatsAppRepository(Protocol):
    # the channel principal
    def account_for(self, token: str, phone_number_id: str) -> dict[str, Any] | None: ...
    def ingest_inbound(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def ingest_inbound_user(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def ingest_status(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def ingest_phone_message(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def ingest_account_event(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def ad_referral(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def customer_photo(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    # people
    def account_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def account_save(self, token: str, tenant_id: uuid.UUID, args: dict[str, Any]) -> dict[str, Any]: ...
    def account_set_status(self, token: str, tenant_id: uuid.UUID, status: str) -> dict[str, Any]: ...
    def waba_in_use_elsewhere(self, token: str, tenant_id: uuid.UUID, waba_id: str) -> bool: ...
    def number_use_set(self, token: str, tenant_id: uuid.UUID, use: str) -> dict[str, Any]: ...
    def customer_check_yes(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]: ...
    def not_a_customer(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, request_id: uuid.UUID) -> dict[str, Any]: ...
    def ignored_list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]: ...
    def not_a_customer_check(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]: ...
    def not_a_customer_people(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> list[dict[str, Any]]: ...
    def ignored_undo(self, token: str, tenant_id: uuid.UUID, ignored_id: uuid.UUID) -> dict[str, Any]: ...
    def template_list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]: ...
    def template_save(self, token: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def template_set_status(self, token: str, tenant_id: uuid.UUID, template_id: uuid.UUID, status: str) -> dict[str, Any]: ...
    def school_template_list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]: ...
    def school_sending_facts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def school_template_set_category(self, token: str, tenant_id: uuid.UUID, template_id: uuid.UUID, category: str) -> dict[str, Any]: ...
    def school_template_save(self, token: str, tenant_id: uuid.UUID, kind: str, language: str, body: str, blanks: list[str], edited: bool) -> dict[str, Any]: ...
    def school_template_set_meta_name(self, token: str, tenant_id: uuid.UUID, template_id: uuid.UUID, meta_name: str) -> dict[str, Any]: ...
    def conversation_list(self, token: str, tenant_id: uuid.UUID, limit: int, before: datetime | None) -> list[dict[str, Any]]: ...
    def conversation_thread(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, limit: int, before: datetime | None) -> dict[str, Any]: ...
    def conversation_mark_read(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> None: ...
    def conversation_mark(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> str: ...
    def conversation_set_assistant(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, enabled: bool) -> dict[str, Any]: ...
    def conversation_set_done(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, done: bool) -> dict[str, Any]: ...
    def customer_settings_get(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]: ...
    def customer_settings_set(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, assistant: str | None, limit_mode: str | None, limit: int | None) -> dict[str, Any]: ...
    def conversation_media(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, after: uuid.UUID | None, limit: int) -> list[dict[str, Any]]: ...
    def customer_photos(self, token: str, tenant_id: uuid.UUID, message_ids: list[uuid.UUID]) -> list[dict[str, Any]]: ...


class PostgrestWhatsAppRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: httpx.Client | None = None, server_token: Callable[[], str] | None = None) -> None:
        self._anon_key = anon_key
        self._server_token = server_token   # app/server_calls.py
        self._client = client or httpx.Client(base_url=rest_url, timeout=httpx.Timeout(20.0, connect=5.0))

    def close(self) -> None:
        self._client.close()

    @staticmethod
    def _classify(status: int, body: Any) -> Exception:
        code = str(body.get("code", "")) if isinstance(body, dict) else ""
        if code == "SM621":
            return WhatsAppStateError(code)
        if code == "SM631":
            return HasBusinessRecordsError(code)
        if code == "SM632":
            return NoNumberToIgnoreError(code)
        if code == "SM221":
            return KeyNotRecordedError(code)
        if code == "SM306":
            return MfaRequired(code)
        if code == "23503":
            return NotFoundError(code)
        return classify_error(status, body)

    def _rpc(self, token: str, function: str, args: dict[str, Any], *, timeout: float | None = None) -> Any:
        headers = {"apikey": self._anon_key, "Accept": "application/json", "Authorization": f"Bearer {token}"}
        try:
            if timeout is None:
                response = self._client.post(f"/rpc/{function}", json=args, headers=headers)
            else:
                response = self._client.post(f"/rpc/{function}", json=args, headers=headers, timeout=httpx.Timeout(timeout, connect=5.0))
        except httpx.HTTPError as exc:
            logger.error("whatsapp data layer unreachable: %s", exc.__class__.__name__)
            raise UpstreamError("data layer unreachable") from None
        if response.is_success:
            if response.status_code == 204 or not response.content:
                return None
            try:
                return response.json()
            except ValueError:
                raise UpstreamError("data layer returned a non-JSON body") from None
        try:
            body = response.json()
        except ValueError:
            body = None
        raise self._classify(response.status_code, body)

    def _object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        result = self._rpc(token, function, args)
        if not isinstance(result, dict):
            raise UpstreamError("unexpected function result")
        return result

    def _array(self, token: str, function: str, args: dict[str, Any]) -> list[dict[str, Any]]:
        result = self._rpc(token, function, args)
        if not isinstance(result, list):
            raise UpstreamError("unexpected function result")
        return [r for r in result if isinstance(r, dict)]

    # ------------------------------------------------------------------ the channel principal
    def account_for(self, token: str, phone_number_id: str) -> dict[str, Any] | None:
        result = self._rpc(token, "wa_account_for", {"p_phone_number_id": phone_number_id})
        return result if isinstance(result, dict) else None

    def ingest_inbound(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._object(token, "wa_ingest_inbound", args)

    def ingest_inbound_user(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        """A customer Meta gave no number for (a WhatsApp username): kept by a keyed hash of Meta's id, never contactable from here (migration 20261231998620)."""
        return self._object(token, "wa_ingest_inbound_user", args)

    def ingest_status(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._object(token, "wa_ingest_status", args)

    def ingest_phone_message(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._object(token, "wa_ingest_phone_message", args)

    def ingest_account_event(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._object(token, "wa_ingest_account_event", args)

    def ad_referral(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        """A chat that started from a Click-to-WhatsApp ad (migration 20261231910000): the lead's source and campaign."""
        return self._object(token, "wa_ad_referral", args)

    def customer_photo(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        """The message just stored was a photo: Meta's id of it, for the worker (migration 20261231998890)."""
        return self._object(token, "wa_customer_photo", args)

    # ------------------------------------------------------------------ people
    def account_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._object(token, "whatsapp_account_get", {"p_tenant_id": str(tenant_id)})

    def account_save(self, token: str, tenant_id: uuid.UUID, args: dict[str, Any]) -> dict[str, Any]:
        if self._server_token is not None and (user := user_of(token)) is not None:   # bound by the server, for this person
            return self._object(self._server_token(), "whatsapp_account_save_for", {"p_user": user, "p_tenant_id": str(tenant_id), **args})
        return self._object(token, "whatsapp_account_save", {"p_tenant_id": str(tenant_id), **args})

    def account_set_status(self, token: str, tenant_id: uuid.UUID, status: str) -> dict[str, Any]:
        return self._object(token, "whatsapp_account_set_status", {"p_tenant_id": str(tenant_id), "p_status": status})

    def waba_in_use_elsewhere(self, token: str, tenant_id: uuid.UUID, waba_id: str) -> bool:
        """Whether another workspace receives through (or is connecting to) this Meta account now (migration 20261231998725, server only): our app is then never unsubscribed from it.
        Without the server's own identity the answer is "yes": an unsubscribe is never risked on a guess."""
        user = user_of(token)
        if self._server_token is None or user is None:
            return True
        return self._rpc(self._server_token(), "whatsapp_waba_in_use_elsewhere", {"p_user": user, "p_tenant_id": str(tenant_id), "p_waba_id": waba_id}) is True

    # "Not a customer" and "Is this a customer?" (migration 20261231998730)
    def number_use_set(self, token: str, tenant_id: uuid.UUID, use: str) -> dict[str, Any]:
        return self._object(token, "whatsapp_number_use_set", {"p_tenant_id": str(tenant_id), "p_use": use})

    def customer_check_yes(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]:
        return self._object(token, "customer_check_yes", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id)})

    def not_a_customer(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, request_id: uuid.UUID) -> dict[str, Any]:
        # the erasure inside may take long: the database allows the call 300 s (migration 20261231998730), the API waits as long
        result = self._rpc(token, "not_a_customer", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id), "p_request_id": str(request_id)}, timeout=310.0)
        if not isinstance(result, dict):
            raise UpstreamError("unexpected function result")
        return result

    def not_a_customer_people(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> list[dict[str, Any]]:
        return self._array(token, "not_a_customer_people", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id)})

    def ignored_list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return self._array(token, "ignored_numbers_list", {"p_tenant_id": str(tenant_id)})

    def not_a_customer_check(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]:
        return self._object(token, "not_a_customer_check", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id)})

    def ignored_undo(self, token: str, tenant_id: uuid.UUID, ignored_id: uuid.UUID) -> dict[str, Any]:
        return self._object(token, "ignored_number_undo", {"p_tenant_id": str(tenant_id), "p_id": str(ignored_id)})

    def template_list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return self._array(token, "wa_template_list", {"p_tenant_id": str(tenant_id)})

    def template_save(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._object(token, "wa_template_save", args)

    def template_set_status(self, token: str, tenant_id: uuid.UUID, template_id: uuid.UUID, status: str) -> dict[str, Any]:
        return self._object(token, "wa_template_set_status", {"p_tenant_id": str(tenant_id), "p_id": str(template_id), "p_status": status})

    def school_template_list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return self._array(token, "school_template_list", {"p_tenant_id": str(tenant_id)})

    def school_sending_facts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._object(token, "school_sending_facts", {"p_tenant_id": str(tenant_id)})

    def school_template_set_category(self, token: str, tenant_id: uuid.UUID, template_id: uuid.UUID, category: str) -> dict[str, Any]:
        return self._object(token, "school_template_set_category", {"p_tenant_id": str(tenant_id), "p_id": str(template_id), "p_category": category})

    def school_template_save(self, token: str, tenant_id: uuid.UUID, kind: str, language: str, body: str, blanks: list[str], edited: bool) -> dict[str, Any]:
        return self._object(token, "school_template_save", {"p_tenant_id": str(tenant_id), "p_kind": kind, "p_language": language, "p_body": body, "p_blanks": blanks, "p_edited": edited})

    def school_template_set_meta_name(self, token: str, tenant_id: uuid.UUID, template_id: uuid.UUID, meta_name: str) -> dict[str, Any]:
        return self._object(token, "school_template_set_meta_name", {"p_tenant_id": str(tenant_id), "p_id": str(template_id), "p_meta_name": meta_name})

    def conversation_list(self, token: str, tenant_id: uuid.UUID, limit: int, before: datetime | None) -> list[dict[str, Any]]:
        return self._array(token, "conversation_list", {"p_tenant_id": str(tenant_id), "p_limit": limit, "p_before": before.isoformat() if before else None})

    def conversation_thread(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, limit: int, before: datetime | None) -> dict[str, Any]:
        return self._object(token, "conversation_thread", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id), "p_limit": limit, "p_before": before.isoformat() if before else None})

    # chat marks (migration 20261231998892): one short opaque string that changes when what the open chat shows changes
    def conversation_mark(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> str:
        return self._mark(self._rpc(token, "conversation_mark", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id)}))

    @staticmethod
    def _mark(result: Any) -> str:
        if not isinstance(result, str) or not result:
            raise UpstreamError("unexpected function result")
        return result

    def conversation_set_assistant(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, enabled: bool) -> dict[str, Any]:
        return self._object(token, "conversation_set_assistant", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id), "p_enabled": enabled})

    def conversation_set_done(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, done: bool) -> dict[str, Any]:
        return self._object(token, "conversation_set_done", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id), "p_done": done})

    # settings and photos of one customer (migration 20261231998852)
    def customer_settings_get(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]:
        return self._object(token, "customer_chat_settings_get", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id)})

    def customer_settings_set(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, assistant: str | None, limit_mode: str | None, limit: int | None) -> dict[str, Any]:
        return self._object(token, "customer_chat_settings_set", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id), "p_assistant": assistant, "p_limit_mode": limit_mode, "p_limit": limit})

    def conversation_media(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, after: uuid.UUID | None, limit: int) -> list[dict[str, Any]]:
        return self._array(token, "conversation_media", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id), "p_after": str(after) if after else None, "p_limit": limit})

    def customer_photos(self, token: str, tenant_id: uuid.UUID, message_ids: list[uuid.UUID]) -> list[dict[str, Any]]:
        return self._array(token, "conversation_customer_photos", {"p_tenant_id": str(tenant_id), "p_message_ids": [str(i) for i in message_ids]})

    def conversation_mark_read(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> None:
        self._rpc(token, "conversation_mark_read", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id)})
