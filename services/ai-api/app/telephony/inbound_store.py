"""The database side of an inbound call, as the registered scheduler account (the only principal `phone_line_find` answers; `phone_call_begin/_update/_finish` accept it for any workspace). Synchronous: the call
session runs it in a thread. The caller's number is never written here: an inbound call row has no contact until a person links one."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import datetime
from typing import Any, Protocol

from app.rpc_base import RpcClient
from app.telephony import visit_week
from app.telephony.line_limits import WorkspaceLines
from app.telephony.outcome import CallOutcome

log = logging.getLogger("app.telephony.inbound_store")


class Principal(Protocol):
    def token(self) -> str: ...
    def invalidate(self) -> None: ...


LINE_TTL_S = 300.0
LINE_FRESH_S = 15.0        # older than this the row is read again beside the call's admission: Pause and Go live reach the next call
LINE_FRESH_WAIT_S = 0.5    # ... which waits this long for it at most, then goes on with the row it has
FACT_PACK_TTL_S = 60.0


class InboundStore:
    def __init__(self, rpc: RpcClient, principal: Principal, *, wallet_enforced: bool = False, kyc_enforced: bool = False, workspace_lines: WorkspaceLines | None = None, live: bool = False) -> None:
        self._rpc, self._principal = rpc, principal
        self.workspace_lines = workspace_lines   # EXTRA_LINES: how many calls a workspace may have at once (None = only the deployment's limit)
        self._kyc = kyc_enforced   # KYC_PER_CLIENT: a number whose business is not verified yet takes no real call
        self._wallet = wallet_enforced   # BILLING_CHARGE_CALLS: an inbound call past the wallet's floor is refused (see app.wallet_gate)
        self._live = live   # TELEPHONY_MODE=live: a caller is a real caller, so the call is charged and counted. A sandbox deployment's calls are tests: free, and marked as tests
        self._lines: dict[str, tuple[float, dict[str, Any]]] = {}
        self._asked: dict[str, float] = {}   # when a kept row was last read again
        self._again = ThreadPoolExecutor(max_workers=4, thread_name_prefix="line-row")
        self._packs: dict[uuid.UUID, tuple[float, dict[str, Any]]] = {}

    def scheduler_token(self) -> str:
        """The phone server's own token (the registered scheduler account), for the few calls that are not a call session's (ending a placed call nobody answered)."""
        return self._principal.token()

    def _call(self, function: str, args: dict[str, Any]) -> Any:
        return self._rpc.call(self._principal.token(), function, args)

    def number_activated(self, number: str) -> None:
        """A working call leg used this number: the database records it once (the proof the phone network switched the number on)."""
        self._call("number_activated", {"p_number": number})

    def number_audio_refused(self, number: str) -> None:
        """A call arrived on this number with audio that is not A-law: it takes no calls until the team looks at it."""
        self._call("number_audio_refused", {"p_number": number})

    def line_find(self, number: str) -> dict[str, Any] | None:
        """The line's row (its workspace, whether it answers, the names a call says), with `lines` (how many calls the workspace may have at once) when EXTRA_LINES is on and it could be read. The lines
        come from their own, shorter memory (line_limits.py), so a line bought or paused applies within seconds, not within the minutes the row is kept."""
        hit = self._lines.get(number)
        now = time.monotonic()
        again = None
        if hit is not None and now - hit[0] < LINE_TTL_S and now - max(hit[0], self._asked.get(number, 0.0)) >= LINE_FRESH_S:
            self._asked[number] = now
            again = self._again.submit(self._read_line_row, number)   # beside the read of the lines below, which is as old: the call does not wait for two reads after each other
        found = self._line_row(number)
        total = None
        if found is not None and self.workspace_lines is not None:
            with suppress(ValueError):
                total = self.workspace_lines.total(uuid.UUID(str(found.get("tenant_id"))))
        if again is not None:
            try:
                found = again.result(LINE_FRESH_WAIT_S)
            except Exception as exc:  # noqa: BLE001 - slow or failed: the row we have, as before (a late answer is there for the next call)
                log.warning("line_row not_fresh %s", exc.__class__.__name__)
        return {**found, "lines": total} if found is not None and total is not None else found

    def _line_row(self, number: str) -> dict[str, Any] | None:
        """A found line is remembered for LINE_TTL_S, so a call's admission does not wait for the database
        (owner, 6 Nov 2026: first sound under a second); a change to a line (paused, renamed) applies within LINE_FRESH_S (`line_find`)."""
        hit = self._lines.get(number)
        if hit is not None and time.monotonic() - hit[0] < LINE_TTL_S:
            return dict(hit[1])
        return self._read_line_row(number)

    def _read_line_row(self, number: str) -> dict[str, Any] | None:
        now = time.monotonic()
        out = self._call("phone_line_find", {"p_number": number})
        found = out if isinstance(out, dict) else None
        blocked = False
        if found is not None and self._wallet:
            wallet = found.get("wallet")
            blocked = isinstance(wallet, dict) and wallet.get("inbound_ok") is False
            found["wallet_inbound_blocked"] = blocked
        if found is not None and self._kyc:
            kyc_blocked = found.get("kyc_pending") is True
            found["kyc_blocked"] = kyc_blocked
            blocked = blocked or kyc_blocked
        if found is not None and not blocked:   # a "blocked" answer is never remembered: after a top-up the very next call must be answered
            self._lines[number] = (now, dict(found))
        else:
            self._lines.pop(number, None)
        return found

    def begin(self, tenant_id: uuid.UUID, language: str, provider: str = "exotel", refuse_reason: str | None = None, ai_disclosed: bool = True) -> uuid.UUID:
        out = self._call("phone_call_begin", {"p_tenant_id": str(tenant_id), "p_direction": "inbound", "p_provider": provider, "p_sandbox": not self._live, "p_purpose": "inbound", "p_language": language,
                                               "p_ai_disclosed": bool(ai_disclosed), "p_refuse_reason": refuse_reason})
        return uuid.UUID(str(out["id"]))

    def do_not_call(self, tenant_id: uuid.UUID, call_id: uuid.UUID, phone: str, keys: dict[str, object] | None, unsure: bool) -> dict[str, Any]:
        """What the person said on this call goes on the business's do-not-call list. `unsure`: asked once and not clearly answered (on the list, but the Owner can take it off after looking)."""
        out = self._call("phone_do_not_call_record", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_phone": phone, "p_keys": keys, "p_unsure": unsure})
        return out if isinstance(out, dict) else {}

    def record_follow_up(self, tenant_id: uuid.UUID, call_id: uuid.UUID, why: str) -> bool:
        """A follow-up the assistant is about to promise, written on the call while it is on. True only when it was written."""
        out = self._call("phone_follow_up_record", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_why": why})
        return isinstance(out, dict) and out.get("recorded") is True

    def keep_call_back_number(self, tenant_id: uuid.UUID, call_id: uuid.UUID, phone: str, keys: dict[str, object] | None = None) -> bool:
        """The caller's number of an incoming call that raised a to-do somebody must call back (migration 20261231995200). Never logged. True when a row stands for this call."""
        out = self._call("phone_call_back_number_record", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_phone": phone, "p_keys": keys})
        return isinstance(out, dict) and out.get("kept") is True

    def clear_call_back_number(self, tenant_id: uuid.UUID, call_id: uuid.UUID) -> None:
        """The caller said "do not call me again": nothing of their number is kept."""
        self._call("phone_call_back_number_clear", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id)})

    def match_person(self, tenant_id: uuid.UUID, call_id: uuid.UUID, phone: str) -> bool:
        """The call belongs to the one saved contact with this number, if there is one (CALL_HISTORY_MATCH, migration 20261231998852). The number is compared and not stored. Never logged."""
        out = self._call("phone_call_match_person", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_phone": phone})
        return isinstance(out, dict) and out.get("tied") is True

    def caller_memory(self, tenant_id: uuid.UUID, phone: str) -> dict[str, Any]:
        """What the assistant may know about the person with this number (caller_memory.py). One read at the start of an incoming call; the number is compared in the database and stored nowhere."""
        out = self._call("phone_caller_memory", {"p_tenant_id": str(tenant_id), "p_phone": phone})
        return out if isinstance(out, dict) else {}

    def caller_visits(self, tenant_id: uuid.UUID, phone: str) -> dict[str, Any]:
        """The visits to come of the calling number, and what it asked for on earlier calls (visit_change.py; migration 20261231998855). The number is compared in the database and stored nowhere."""
        out = self._call("phone_caller_visits", {"p_tenant_id": str(tenant_id), "p_phone": phone})
        return out if isinstance(out, dict) else {}

    def change_visit(self, tenant_id: uuid.UUID, call_id: uuid.UUID, phone: str, visit_id: uuid.UUID, wish: str, before: datetime, after: datetime | None, language: str, clear: bool) -> dict[str, Any]:
        """Move or cancel this visit, or ask the team: the database decides and says which. Once per call and visit. Never logged."""
        out = self._call("phone_visit_change", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_phone": phone, "p_visit_id": str(visit_id), "p_wish": wish, "p_from": before.isoformat(),
                                                "p_to": after.isoformat() if after is not None else None, "p_language": language, "p_clear": clear})
        return out if isinstance(out, dict) else {}

    def close_visit_ask(self, tenant_id: uuid.UUID, call_id: uuid.UUID, phone: str, old_call: uuid.UUID) -> dict[str, Any]:
        """The same number asked for another time: its older wish, which nobody booked yet, leaves Today."""
        out = self._call("phone_visit_ask_close", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_phone": phone, "p_old_call": str(old_call)})
        return out if isinstance(out, dict) else {}

    def keep_hung_up(self, tenant_id: uuid.UUID, call_id: uuid.UUID, phone: str, keys: dict[str, Any], also: dict[str, Any], why: str, seconds: int) -> bool:
        """The number of a caller nobody could help (HUNG_UP_CALL_BACK, migration 20261231998838). Never logged. False when the database would not keep it (stopped, not a customer, already waiting)."""
        out = self._call("phone_hung_up_record", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_phone": phone, "p_keys": keys, "p_also": also, "p_why": why, "p_seconds": seconds})
        return isinstance(out, dict) and out.get("kept") is True

    def close_hung_up(self, tenant_id: uuid.UUID, phone: str) -> None:
        """The same number called again and was helped."""
        self._call("phone_hung_up_served", {"p_tenant_id": str(tenant_id), "p_phone": phone})

    def call_samples(self, tenant_id: uuid.UUID) -> dict[str, Any]:
        """What the business chose for "a caller asks for photos", and (only for "whatsapp") the items a photo may be shown of, the newest first (migration 20261231998826)."""
        out = self._call("scheduler_call_samples_get", {"p_tenant_id": str(tenant_id)})
        return out if isinstance(out, dict) else {}

    def send_call_samples(self, tenant_id: uuid.UUID, call_id: uuid.UUID, phone: str, keys: dict[str, Any], also: dict[str, Any], photo_ids: list[str], intro: str, language: str) -> dict[str, Any]:
        """The photos the caller asked for, into the outbox (or first an approved message that asks for a reply). The database decides whether this person may get anything and answers with one closed word. Never logged."""
        out = self._call("scheduler_call_samples_send", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_phone": phone, "p_keys": keys, "p_also": also, "p_photo_ids": photo_ids, "p_intro": intro, "p_language": language})
        return out if isinstance(out, dict) else {}

    def visit_confirmation_ask(self, tenant_id: uuid.UUID, phone: str, keys: dict[str, Any], also: dict[str, Any]) -> dict[str, Any]:
        """May this caller be asked whether the shop shall send the visit's details on WhatsApp (migration 20261231998828)? {ask, reason}. Never logged."""
        out = self._call("scheduler_visit_confirmation_ask", {"p_tenant_id": str(tenant_id), "p_phone": phone, "p_keys": keys, "p_also": also})
        return out if isinstance(out, dict) else {}

    def for_call(self, tenant_id: uuid.UUID) -> CallRow:
        return CallRow(self, tenant_id)

    def visit_week(self, tenant_id: uuid.UUID) -> list[dict[str, Any]] | None:
        """The free visit times of today and the next seven days (every one), and a row with `none` (closed | full | over) for each day without one. A database without migration 20261231998820 refuses: the caller of this
        reads the short lists below."""
        out = self._call("visit_slots_for_call", {"p_tenant_id": str(tenant_id), "p_days": visit_week.DAYS, "p_limit": visit_week.LIMIT})
        return [s for s in out if isinstance(s, dict)] if isinstance(out, list) else None

    def visit_slots(self, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        """The next free visit slots for this call (empty without the visits module)."""
        out = self._call("visit_slots_for_call", {"p_tenant_id": str(tenant_id)})
        return [s for s in out if isinstance(s, dict)] if isinstance(out, list) else []

    def visit_slots_over_the_day(self, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        """For a shop one walks into: up to four free slots spread over each of three days (migration 20261231998812; an older database gives the earliest twelve)."""
        out = self._call("visit_slots_for_call", {"p_tenant_id": str(tenant_id), "p_limit": 12})
        return [s for s in out if isinstance(s, dict)] if isinstance(out, list) else []

    def call_corrections(self, tenant_id: uuid.UUID) -> list[str]:
        """The owner's latest notes from "Correct it" (app v4; migration 20261231330000): how to talk, never a caller's details; at most five, newest first."""
        out = self._call("call_corrections_for_call", {"p_tenant_id": str(tenant_id)})
        return [str(x) for x in out][:5] if isinstance(out, list) else []

    def mention_ai(self, tenant_id: uuid.UUID) -> bool:
        """The workspace's "mention that I'm an AI in the greeting" switch for this call (the scheduler account reads it). ON when nothing is saved or anything is unclear: never fewer words than the safe default."""
        out = self._call("phone_mention_ai_for_call", {"p_tenant_id": str(tenant_id)})
        return out is not False

    def monitored(self, tenant_id: uuid.UUID) -> bool:
        """Has this workspace's Owner switched on listening in / taking over a live call (public.phone_monitored_for_call)? False when nothing is saved or anything is unclear: the line is then not said."""
        return self._call("phone_monitored_for_call", {"p_tenant_id": str(tenant_id)}) is True

    def call_sound(self, tenant_id: uuid.UUID) -> dict[str, Any] | None:
        """The workspace's voice choices, voice gender, speed, style and main language (migration 998818) for this call (the scheduler account reads them; app/conversation/sound.py decides what they mean). None when unreadable."""
        out = self._call("call_sound_for_call", {"p_tenant_id": str(tenant_id)})
        return out if isinstance(out, dict) else None

    def hand_over(self, tenant_id: uuid.UUID) -> dict[str, Any] | None:
        """The phone a caller who asks for a person is connected to, and when (public.call_hand_over_for_call); None: the shop did not choose it. Never logged."""
        out = self._call("call_hand_over_for_call", {"p_tenant_id": str(tenant_id)})
        return out if isinstance(out, dict) else None

    def employee_runtime(self, tenant_id: uuid.UUID, employee_id: uuid.UUID | None, line: str | None) -> dict[str, Any] | None:
        """The AI employee that answers this line or does this task (migration 992750; the scheduler account): the default employee when none is named or the named one is not on. None when unreadable."""
        out = self._call("employee_runtime", {"p_tenant_id": str(tenant_id), "p_employee_id": str(employee_id) if employee_id else None, "p_line": line})
        return out if isinstance(out, dict) else None

    def employee_tag(self, tenant_id: uuid.UUID, call_id: uuid.UUID, employee_id: uuid.UUID) -> None:
        """Marks which AI employee took a call (migration 992760); best effort."""
        self._call("employee_call_tag", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_employee_id": str(employee_id)})

    def telephony_alert(self, ok: bool, detail: str | None = None) -> None:
        """A "Needs you" item for the owner and finance (the scheduler account raises it): a telephony thing that needs a person, or its all-clear."""
        self._call("ops_telephony_setting_report", {"p_ok": ok, "p_detail": (detail or "")[:480] or None})

    def fact_pack(self, tenant_id: uuid.UUID) -> dict[str, Any] | None:
        """What an AI call may use to answer about the business (migration 988600): notes, FAQ answers, hours, catalogue, the current price list. Read at the START of a call (never per turn) and remembered for
        FACT_PACK_TTL_S, so a call's start does not wait for the database; an edit applies within that time. None when unreadable (the call then states no facts, as before)."""
        now = time.monotonic()
        hit = self._packs.get(tenant_id)
        if hit is not None and now - hit[0] < FACT_PACK_TTL_S:
            return dict(hit[1])
        out = self._call("phone_fact_pack", {"p_tenant_id": str(tenant_id)})
        pack = out if isinstance(out, dict) else None
        if pack is not None:
            from app.calendar_in import (
                links as booking_links,  # CALENDAR_IN: the owner's own booking page, only when they turned sharing on
            )

            if booking_links.PROVIDER is not None:
                try:
                    fact = booking_links.PROVIDER(tenant_id)
                except Exception:  # noqa: BLE001 - a call without the link is the call as before
                    fact = None
                if fact:
                    pack["booking_fact"] = fact
            self._packs[tenant_id] = (now, dict(pack))
        return pack

    def order_facts(self, tenant_id: uuid.UUID, caller: str | None) -> list[dict[str, Any]]:
        """The caller's OWN store orders (at most three; migration 992340), for the call's fact pack. Only the caller's own number is looked up; [] when none, when the number is not a mobile or on any failure."""
        from app.lead_sources.phones import check_phone

        phone = check_phone(caller).stored if caller else None
        if not phone:
            return []
        out = self._call("commerce_order_facts", {"p_tenant_id": str(tenant_id), "p_phone": phone})
        return [r for r in out if isinstance(r, dict)] if isinstance(out, list) else []

    def qualification(self, tenant_id: uuid.UUID, job: str) -> dict[str, Any] | None:
        """The job's own questions and rule for this call (migration 20261231997920; the scheduler account reads them); None when the job asks nothing."""
        out = self._call("phone_qualification_for_call", {"p_tenant_id": str(tenant_id), "p_job": job})
        return out if isinstance(out, dict) and out else None

    def talk_training(self, tenant_id: uuid.UUID) -> dict[str, Any] | None:
        """The Owner's "How I talk to customers" for this call (the scheduler account reads it); None when nothing is saved."""
        out = self._call("talk_training_for_call", {"p_tenant_id": str(tenant_id)})
        return out if isinstance(out, dict) else None


class CallRow:
    """`CallStore` (app/telephony/call_session.py) for one call of one workspace."""

    def __init__(self, store: InboundStore, tenant_id: uuid.UUID) -> None:
        self._store, self._tenant = store, tenant_id

    def mark_in_progress(self, call_id: uuid.UUID, provider_call_sid: str | None) -> None:
        self._store._call("phone_call_update", {"p_tenant_id": str(self._tenant), "p_call_id": str(call_id), "p_state": "in_progress", "p_provider_call_sid": provider_call_sid})

    def state(self, call_id: uuid.UUID) -> str | None:
        """How the row stands now (read only)."""
        out = self._store._call("phone_call_state", {"p_tenant_id": str(self._tenant), "p_call_id": str(call_id)})
        return str(out["state"]) if isinstance(out, dict) and out.get("state") else None

    def note(self, call_id: uuid.UUID, assistant_name: str | None, line_id: str | None) -> None:
        """The assistant's name and the line this call came in on (for the live bar). Once; a second note keeps the first."""
        self._store._call("phone_call_note", {"p_tenant_id": str(self._tenant), "p_call_id": str(call_id), "p_assistant_name": assistant_name, "p_line_id": line_id})

    def heartbeat(self, call_id: uuid.UUID) -> None:
        self._store._call("phone_call_heartbeat", {"p_tenant_id": str(self._tenant), "p_call_id": str(call_id)})

    def book_from_call(self, call_id: uuid.UUID) -> None:
        """The visit time the caller agreed to (captured.visit_at) becomes a booking when the call is a customer's (it has a lead) and the owner lets the assistant book. One stable id per call: a retry books once."""
        visit_id = uuid.uuid5(uuid.NAMESPACE_URL, f"sme-ai-appointment-call:{self._tenant}:{call_id}")
        self._store._call("appointment_book_from_call", {"p_tenant_id": str(self._tenant), "p_call_id": str(call_id), "p_visit_id": str(visit_id)})

    def record_follow_up(self, call_id: uuid.UUID, why: str) -> bool:
        return self._store.record_follow_up(self._tenant, call_id, why)

    def keep_questions(self, call_id: uuid.UUID, items: list[dict[str, str]]) -> None:
        """The questions the assistant had no answer to (migration 20261231998830), for the shop to answer once."""
        self._store._call("unanswered_question_record", {"p_tenant_id": str(self._tenant), "p_source": "call", "p_source_id": str(call_id), "p_items": items})

    def set_qualification(self, call_id: uuid.UUID, answers: dict[str, Any], qualification: str | None, labelled: list[dict[str, Any]] | None = None) -> None:
        """The checked answers to the job's questions, the rule's result and the snapshot of the question words as they were on this call, written while the call is still on (migration 20261231997921)."""
        self._store._call("phone_call_qualify", {"p_tenant_id": str(self._tenant), "p_call_id": str(call_id), "p_answers": answers or None, "p_qualification": qualification, "p_labelled": labelled or None})

    def finish(self, call_id: uuid.UUID, outcome: CallOutcome, duration_s: float) -> None:
        self._store._call("phone_call_finish", {
            "p_tenant_id": str(self._tenant), "p_call_id": str(call_id), "p_state": outcome.state, "p_end_reason": outcome.end_reason, "p_outcome": outcome.outcome, "p_category": outcome.category,
            "p_callback_at": outcome.callback_at.isoformat() if outcome.callback_at else None, "p_captured": outcome.captured or None, "p_summary": outcome.summary,
            "p_transcript": outcome.transcript or None, "p_cost_paise": outcome.cost_paise,
        })
