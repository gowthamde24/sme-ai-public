"""The phone calls behind an interface (Supabase PostgREST; job phone-calls part 6). Every call carries the CALLER's token; the functions are those of migration 20261225090000. Failures are classified by SQLSTATE only."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any, Protocol

import httpx

from app.rpc_base import RpcClient
from app.tenancy.repository import RepositoryError
from app.visits.errors import (
    CustomerErasedError,
    PastDateError,
    ShopClosedError,
    SlotFullError,
    SlotInvalidError,
    VisitStateError,
)


class SearchTooOften(RepositoryError):
    """SM962: too many searches of the words said on calls in a minute (20 a minute per person)."""


class CallStateError(RepositoryError):
    """SM961: the call is not in a state that allows this."""


class OwnLineError(RepositoryError):
    """SM524: callers cannot be connected to a number this workspace is answered on."""


class NotPossibleError(RepositoryError):
    """SM525: callers cannot be connected to this number (a line of another workspace: the Owner is not told so)."""


class CorrectionInvalid(RepositoryError):
    """The database refused a correction (a note with a phone number or an e-mail address, or too long)."""


class SandboxCallError(RepositoryError):
    """SM516: a test call has no real caller to book a visit for."""


class NoNumberError(RepositoryError):
    """SM517: no number is kept for the call (none was, it was emptied, or it is older than 14 days)."""


class DoNotCallError(RepositoryError):
    """SM518: the caller asked not to be contacted."""


class AlreadyBookedError(RepositoryError):
    """SM519: the call already has its visit, at another time."""


class VisitCancelledError(RepositoryError):
    """SM520: the call's one visit was cancelled: it is booked again in Visits."""


# "Book this visit" (migration 20261231998690): its own refusals, and those of visit_book it lets through
BOOK_VISIT_ERRORS: dict[str, type[RepositoryError]] = {
    "SM516": SandboxCallError, "SM517": NoNumberError, "SM518": DoNotCallError, "SM519": AlreadyBookedError, "SM520": VisitCancelledError,
    "SM501": VisitStateError, "SM502": CustomerErasedError, "SM511": ShopClosedError, "SM512": SlotInvalidError, "SM513": SlotFullError, "SM514": PastDateError,
}


class CallsRepository(Protocol):
    def list_calls(self, token: str, tenant_id: uuid.UUID, state: str, limit: int, before: datetime | None, bucket: str = "all", status: str | None = None) -> list[dict[str, Any]]: ...
    def counts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def get(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID) -> dict[str, Any]: ...
    def call_back_numbers_for(self, token: str, tenant_id: uuid.UUID, call_ids: Sequence[uuid.UUID]) -> list[dict[str, Any]]: ...
    def handled(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID) -> dict[str, Any]: ...
    def refusal_state(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, keys: list[dict[str, Any]] | None = None) -> dict[str, Any] | None: ...
    def refusal_answer(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, answer: str, keys: list[dict[str, Any]] | None) -> dict[str, Any]: ...
    def demo_start(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def demo_end(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def correct(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, summary: str | None, captured: dict[str, str] | None, note: str | None) -> dict[str, Any]: ...
    def text_retention_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def text_retention_set(self, token: str, tenant_id: uuid.UUID, days: int | None) -> dict[str, Any]: ...
    def search(self, token: str, tenant_id: uuid.UUID, q: str, who: str, direction: str, limit: int, offset: int) -> dict[str, Any]: ...
    def hand_over_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def hand_over_set(self, token: str, tenant_id: uuid.UUID, enabled: bool, phone: str | None, days: list[int], from_minute: int, to_minute: int) -> dict[str, Any]: ...
    def return_call_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def return_call_set(self, token: str, tenant_id: uuid.UUID, enabled: bool) -> dict[str, Any]: ...
    def caller_memory_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def caller_memory_set(self, token: str, tenant_id: uuid.UUID, enabled: bool) -> dict[str, Any]: ...
    def takeover_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def takeover_set(self, token: str, tenant_id: uuid.UUID, enabled: bool) -> dict[str, Any]: ...
    def takeover_event(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, event: str, detail: dict[str, int]) -> None: ...


class PostgrestCallsRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: httpx.Client | None = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, {"SM961": CallStateError, "SM962": SearchTooOften, "SM524": OwnLineError, "SM525": NotPossibleError, "23514": CorrectionInvalid, **BOOK_VISIT_ERRORS}, client=client)

    def close(self) -> None:
        self._rpc.close()

    def list_calls(self, token: str, tenant_id: uuid.UUID, state: str, limit: int, before: datetime | None, bucket: str = "all", status: str | None = None) -> list[dict[str, Any]]:
        return self._rpc.array(token, "phone_calls_list", {"p_tenant_id": str(tenant_id), "p_state": state, "p_limit": limit, "p_before": before.isoformat() if before else None, "p_bucket": bucket, "p_status": status})

    def counts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "phone_calls_counts", {"p_tenant_id": str(tenant_id)})

    def get(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "phone_call_get", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id)})

    def correct(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, summary: str | None, captured: dict[str, str] | None, note: str | None) -> dict[str, Any]:
        """"Correct it" (migration 20261231330000): null keeps a field, an empty string (or {}) clears it."""
        return self._rpc.object(token, "phone_call_correct", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_summary": summary, "p_captured": captured, "p_note": note})

    def corrected_names(self, token: str, tenant_id: uuid.UUID, call_ids: Sequence[uuid.UUID]) -> dict[str, str]:
        """The names a person typed on these calls in place of the one that was heard, by call id (`captured_corrected.name`; the list function does not carry it). Row-level security decides: Owner, Admin, Sales."""
        rows = self._rpc.rows(token, "/phone_calls", {"select": "id,name:captured_corrected->>name", "tenant_id": f"eq.{tenant_id}", "id": f"in.({','.join(str(i) for i in call_ids[:100])})", "captured_corrected->>name": "not.is.null"})
        return {str(r["id"]): r["name"] for r in rows if isinstance(r.get("name"), str)}

    def call_back_numbers_for(self, token: str, tenant_id: uuid.UUID, call_ids: Sequence[uuid.UUID]) -> list[dict[str, Any]]:
        """The numbers kept for these calls (migration 20261231995200; Owner, Admin, Sales; at most 100 calls)."""
        return self._rpc.array(token, "call_back_numbers_for", {"p_tenant_id": str(tenant_id), "p_call_ids": [str(i) for i in call_ids[:100]]})

    def call_visit_states(self, token: str, tenant_id: uuid.UUID, call_ids: Sequence[uuid.UUID]) -> list[dict[str, Any]]:
        """Per call: its visit (if it has one) and whether a number is kept and marked do-not-call; never the number (migration 20261231998690; Owner, Admin, Sales; at most 100 calls)."""
        return self._rpc.array(token, "call_visit_state_for", {"p_tenant_id": str(tenant_id), "p_call_ids": [str(i) for i in call_ids[:100]]})

    def book_visit(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, day: str, slot_start: str, name: str | None, keys: dict[str, Any] | None, also: dict[str, Any] | None = None, send: bool | None = None) -> dict[str, Any]:
        """"Book this visit" (migration 20261231998690): {visit: {id, status, staff_id}, lead_id, contact_id, replayed, handled}. The number is read by the database, never sent from here; `keys` is its keyed scramble, `also` the previous key version's (matching only)."""
        args = {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_date": day, "p_slot_start": slot_start, "p_name": name, "p_keys": keys, "p_also": also}
        return self._rpc.object(token, "call_visit_book", args) if send is None else self._rpc.object(token, "call_visit_book_choice", {**args, "p_send": send})

    def handled(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID) -> dict[str, Any]:
        """A hand-over call was dealt with (the caller was called back): it leaves Today (migration 20261231160000)."""
        return self._rpc.object(token, "phone_call_handled", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id)})

    def refusal_state(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, keys: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
        """"Did they ask not to be called?" (migration 20261231998861): {state, line, answered_at, holds_calls, calls_now, people, and for Owner and Admin numbers: never sent on}, or None when the call has no such question (Owner, Admin, Sales).
        `keys` (Owner, Admin): the keyed scrambles of these numbers, so that `calls_now` also knows a number that is on the do-not-call list by itself."""
        got = self._rpc.call(token, "call_refusal_state", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), **({"p_keys": keys} if keys else {})})
        return got if isinstance(got, dict) else None

    def refusal_answer(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, answer: str, keys: list[dict[str, Any]] | None) -> dict[str, Any]:
        """The answer (Owner, Admin). `keys`: the keyed scrambles of the numbers `refusal_state` named, for the do-not-call list."""
        return self._rpc.object(token, "call_refusal_answer", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_answer": answer, "p_keys": keys})

    def demo_start(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """"Start demo" (migration 20261231650000): a labelled, simulated live call in a workspace the operator flagged demo; {call_id, started}. Any other workspace: refused."""
        return self._rpc.object(token, "demo_start_live_call", {"p_tenant_id": str(tenant_id)})

    def demo_end(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "demo_end_live_call", {"p_tenant_id": str(tenant_id)})

    def search(self, token: str, tenant_id: uuid.UUID, q: str, who: str, direction: str, limit: int, offset: int) -> dict[str, Any]:
        """The words said on calls (migration 20261231996500; Owner and Admin; bounded, audited: the query is never logged)."""
        return self._rpc.object(token, "phone_calls_search", {"p_tenant_id": str(tenant_id), "p_q": q, "p_who": who, "p_direction": direction, "p_limit": limit, "p_offset": offset})

    def text_retention_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "call_text_retention_get", {"p_tenant_id": str(tenant_id)})

    def text_retention_set(self, token: str, tenant_id: uuid.UUID, days: int | None) -> dict[str, Any]:
        """The Owner's choice (migration 20261231996400; the second factor is asked by the database too)."""
        return self._rpc.object(token, "call_text_retention_set", {"p_tenant_id": str(tenant_id), "p_days": days})

    def hand_over_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """Whether a caller who asks for a person is connected to the owner's phone (migration 20261231998829)."""
        return self._rpc.object(token, "call_hand_over_get", {"p_tenant_id": str(tenant_id)})

    def hand_over_set(self, token: str, tenant_id: uuid.UUID, enabled: bool, phone: str | None, days: list[int], from_minute: int, to_minute: int) -> dict[str, Any]:
        """Owner only; a number an assistant answers is refused by the database (SM524: this workspace's, SM525: another's)."""
        return self._rpc.object(token, "call_hand_over_set", {"p_tenant_id": str(tenant_id), "p_enabled": enabled, "p_phone": phone, "p_days": days, "p_from": from_minute, "p_to": to_minute})

    def return_call_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """May the assistant call a person back who hung up (migration 20261231998839)? {enabled, updated_at}. Off until the Owner turns it on."""
        return self._rpc.object(token, "return_call_setting_get", {"p_tenant_id": str(tenant_id)})

    def return_call_set(self, token: str, tenant_id: uuid.UUID, enabled: bool) -> dict[str, Any]:
        """Owner only; the database writes who changed it in the audit trail."""
        return self._rpc.object(token, "return_call_setting_set", {"p_tenant_id": str(tenant_id), "p_enabled": enabled})

    def caller_memory_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """Owner and Admin (the function checks): does the assistant remember returning callers?"""
        return self._rpc.object(token, "caller_memory_get", {"p_tenant_id": str(tenant_id)})

    def caller_memory_set(self, token: str, tenant_id: uuid.UUID, enabled: bool) -> dict[str, Any]:
        """Owner and Admin; every change is in the audit log."""
        return self._rpc.object(token, "caller_memory_set", {"p_tenant_id": str(tenant_id), "p_enabled": enabled})

    def takeover_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """The business's switch for live take-over (job TO, migration 20261231430000): {enabled, updated_at}. Off until the Owner turns it on."""
        return self._rpc.object(token, "call_takeover_get", {"p_tenant_id": str(tenant_id)})

    def takeover_set(self, token: str, tenant_id: uuid.UUID, enabled: bool) -> dict[str, Any]:
        """Owner only; the database audits every change with the old and the new value."""
        return self._rpc.object(token, "call_takeover_set", {"p_tenant_id": str(tenant_id), "p_enabled": enabled})

    def takeover_event(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, event: str, detail: dict[str, int]) -> None:
        """One audit entry for a take-over session event: start, whisper, hang_up or end. `detail` holds numbers only (duration_s, text_chars)."""
        self._rpc.call(token, "call_takeover_event", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_event": event, "p_detail": detail})
