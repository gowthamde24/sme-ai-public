"""Placing a call on Plivo (job 3 phase B, 10 Nov 2026): the gate, the call's row, Plivo's API, and the mapping of how a call that was never answered ended.

  place(token, tenant, to, ...)   1. the business's own Plivo line is the caller id (Plivo: it must be a number rented from Plivo)
                                  2. THE GATE (app/telephony/gate.py check_outbound): the mode, the sandbox list (only numbers the owner owns while the deployment is a sandbox), hours 10:00 to 21:00 IST,
                                     DND, consent, "the AI says it is an AI", the open lines. A refusal is stored on a `refused` call row with its closed word, and nothing is dialled.
                                  3. the call row is begun (queued), Plivo is asked to dial (answer_url = our outbound-answer with the row's id, hangup_url = our hangup with the same), the row is marked ringing.
  Between 2 and 3 the call takes a START TIME (app/telephony/call_start_gap.py: 1.2 seconds between two of our calls); a call that had to wait for it goes through 2 again.
  When the callee picks up, Plivo asks the answer URL (signed); the media socket then runs the same pipeline as an inbound call (inbound_routes.run_admitted with `outbound=`).
  A call nobody answers never opens a socket: Plivo's hangup callback ends the row (busy / no answer / failed / cancelled) through `finish_unanswered`.

Real outbound calls go only to numbers on the sandbox list while TELEPHONY_MODE is `sandbox`; `live` is refused by the gate until TELEPHONY_LIVE_CONFIRMED, and no consent path exists yet (phase B places calls to the owner's own phones). Nothing here logs a phone number."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import time
import uuid
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, NoReturn, Protocol

from app.connectors.phone import normalise
from app.opening.source_phrase import ANY_ENQUIRY, WRITTEN_ENQUIRY, asked_of, visit_tag
from app.rpc_base import RpcClient
from app.suppression.exit_check import ExitCheck
from app.talk_training import introduce as introduce_mod
from app.telephony import gate, persona, return_words
from app.telephony import tone as tone_mod
from app.telephony.call_start_gap import CallStartGap, StartSlot
from app.telephony.line_limits import WorkspaceLines
from app.telephony.plivo_api import PlivoError
from app.tenancy.repository import RepositoryError

log = logging.getLogger("app.telephony.plivo_outbound")
PROVIDER = "plivo"
START_TRIES = 3   # how many start times one call may take when asking the rules again was too slow for the one before
SIGN_IN_QUICK_S = 0.5   # a login check slower than this ages what the rules said: they are asked again
LOGIN_TELL_AFTER = 5   # that many calls in a row stopped by a phone company we cannot reach: from then on it is an ERROR line (the alert), not a passing hiccup
SECOND_WAIT_S = 120.0   # after a call's row is written no new start time is begun later than this: the clean-up lets go of a row that was not dialled after 15 minutes (migration 20261231998785), and must never meet one that still may be
AFTER_DIAL_PAUSES_S = (0.0, 0.5, 2.0)   # writing what came of a dial (the phone company's id, or that it broke): without it the row looks like one that was never dialled
ROW_WRITE_S = 0.3   # what must be left of a start time for writing the call's row before the dial
ALL_DAYS = (1, 2, 3, 4, 5, 6, 7)
TEST_PURPOSE = "visit_reminder"   # a transactional purpose: the test call is not a sales call
TEST_GOAL = ("This is a TEST call placed by the owner of the business to check the phone line and the voice. Greet them, ask whether the voice is clear, answer briefly if they say something, and say one short closing thank-you "
             "when they are done. Do not offer anything, do not ask for anything.")
TEST_OPENING = {"en": "Hello, this is {assistant}, the AI assistant of {business}. This is a test call to check the phone line. Can you hear me clearly?"}
TEST_OPENING_PLAIN = {"en": "Hello, this is {assistant} from {business}. This is a test call to check the phone line. Can you hear me clearly?"}
GOAL_FRAME = ("This call was set up by the owner of the business to a person the owner named, as a rehearsal of a real call. The goal, in the owner's own words: {goal} "
              "You cannot send, book, note, pass on or arrange anything on this call, nobody will call the person afterwards and no number or detail is shared with anyone; never promise otherwise. Never state a price. Say one short closing thank-you when you are done.")
MAX_GOAL = 400


def frame_goal(goal: str) -> str:
    """The goal the owner typed, inside the platform's own frame (what the assistant can and cannot do on a phone call)."""
    return GOAL_FRAME.format(goal=" ".join(goal.split())[:MAX_GOAL])


DEFAULT_DAILY_CAP = 20   # outbound calls per workspace per day while the database does not say (launch week)


def _daily_cap(facts: dict[str, Any]) -> int | None:
    """The platform's daily cap from the call facts. A number is the cap; an explicit null is "no platform cap" (staff set it on purpose, with a reason, in the console); a cap that is missing or not a number (an old facts function, a broken answer) is NOT "no cap": the built-in default applies."""
    if "daily_cap" in facts and facts["daily_cap"] is None:
        return None
    value = facts.get("daily_cap")
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return DEFAULT_DAILY_CAP


def opening_for(kind: str, language: str, tone: str = tone_mod.DEFAULT_TONE, introduce: object | None = None, say_ai: bool = True, source_tag: str | None = None) -> str | None:
    """The words the call opens with (placeholders {assistant} {business}). `say_ai` is the RESOLVED setting "Say 'AI assistant' when greeting" (app/opening/greeting.py): true = "the AI assistant of {business}", false = the name only. A TEST call
    is English; a goal or task call opens in its language, in its tone, with the plain 'is this a good time' line."""
    from app.opening import greeting
    from app.tasks.dialer import OPENERS

    if kind == return_words.KIND:
        return return_words.opening(language, say_ai)

    if (source_tag in WRITTEN_ENQUIRY or asked_of(source_tag) is not None) and kind in ("goal", "task") and introduce is None:
        # a call-back to an ENQUIRY (speed to lead) says where the enquiry was sent (owner, 15 Dec 2026): the default enquiry line of app/opening/render.py, which keeps the AI mention (or the name only) and the "good time" question; a place or a language with no phrase says "your enquiry" (21 Dec 2026: it said no reason at all); a sheet or a list, where nobody enquired, keeps the usual opening
        from app.opening import render

        return render.default_line(language, say_ai, source_tag=source_tag)
    if kind == "test":
        return (TEST_OPENING if say_ai else TEST_OPENING_PLAIN)["en"]
    if not say_ai:
        return tone_mod.opener(language, tone, introduce, say_ai=False) or greeting.plain_outbound(language)
    return tone_mod.opener(language, tone, introduce) or OPENERS.get(language, OPENERS["en"])


class PendingGoals:
    """The goal text of calls just placed, kept in memory (one server) for the few seconds until the callee picks up. It is never put in an address (the hosting logs addresses) and never in the database."""

    def __init__(self, ttl_s: float = 600.0, clock: Callable[[], float] = time.monotonic) -> None:
        self._ttl, self._clock = ttl_s, clock
        self._items: dict[uuid.UUID, tuple[float, str]] = {}
        self._questions: dict[uuid.UUID, tuple[float, tuple[dict[str, str], ...]]] = {}
        self._extras: dict[uuid.UUID, tuple[str, bool, tuple[str, str | None] | None]] = {}
        self._sources: dict[uuid.UUID, tuple[float, str]] = {}   # where the enquiry behind a speed-to-lead call was sent (a source tag): the opening says it
        self._jobs: dict[uuid.UUID, tuple[float, str]] = {}   # the job that placed the call (app/opening/greeting.JOB_KINDS): its own "say AI when greeting" applies when the callee picks up
        self._employees: dict[uuid.UUID, tuple[float, uuid.UUID]] = {}   # the AI employee that does the call (EMPLOYEES)
        self._people: dict[uuid.UUID, tuple[str | None, str | None]] = {}   # (the called person's name, their gender when KNOWN): the Respectful tone addresses a named person as "Name గారు"

    def put(self, call_id: uuid.UUID, goal: str, tone: str = tone_mod.DEFAULT_TONE, *, owner_test: bool = False, introduce: tuple[str, str | None] | None = None, questions: tuple[dict[str, str], ...] = ()) -> None:
        now = self._clock()
        for key in [k for k, (at, _) in self._items.items() if now - at > self._ttl]:
            del self._items[key]
            self._extras.pop(key, None)
            self._people.pop(key, None)
            self._jobs.pop(key, None)
        for key in [k for k, (at, _) in self._questions.items() if now - at > self._ttl]:
            del self._questions[key]
        self._items[call_id] = (now, goal)
        if questions:
            self._questions[call_id] = (now, questions)
        self._extras[call_id] = (tone if tone in tone_mod.TONES else tone_mod.DEFAULT_TONE, owner_test, introduce if owner_test else None)

    def take_questions(self, call_id: uuid.UUID) -> tuple[dict[str, str], ...]:
        """The questions of the plan this call carries (a Lead Desk task call), once."""
        item = self._questions.pop(call_id, None)
        return item[1] if item is not None and self._clock() - item[0] <= self._ttl else ()

    def take_extras(self, call_id: uuid.UUID) -> tuple[str, bool, tuple[str, str | None] | None]:
        """(tone, owner_test, introduce) this call was placed with (once). The default: friendly, a customer call, the business name."""
        return self._extras.pop(call_id, (tone_mod.DEFAULT_TONE, False, None))

    def keep_person(self, call_id: uuid.UUID, name: str | None, gender: str | None) -> None:
        if name or gender:
            self._people[call_id] = (name, gender)

    def keep_job(self, call_id: uuid.UUID, job: str | None) -> None:
        now = self._clock()
        for key in [k for k, (at, _) in self._jobs.items() if now - at > self._ttl]:   # a call nobody answered is never taken: forgotten here
            del self._jobs[key]
        if job:
            self._jobs[call_id] = (now, job)

    def keep_source(self, call_id: uuid.UUID, source_tag: str | None) -> None:
        now = self._clock()
        for key in [k for k, (at, _) in self._sources.items() if now - at > self._ttl]:
            del self._sources[key]
        if source_tag:
            self._sources[call_id] = (now, source_tag)

    def take_source(self, call_id: uuid.UUID) -> str | None:
        item = self._sources.pop(call_id, None)
        return item[1] if item is not None and self._clock() - item[0] <= self._ttl else None

    def keep_employee(self, call_id: uuid.UUID, employee_id: uuid.UUID | None) -> None:
        now = self._clock()
        for key in [k for k, (at, _) in self._employees.items() if now - at > self._ttl]:
            del self._employees[key]
        if employee_id:
            self._employees[call_id] = (now, employee_id)

    def take_employee(self, call_id: uuid.UUID) -> uuid.UUID | None:
        item = self._employees.pop(call_id, None)
        return item[1] if item is not None and self._clock() - item[0] <= self._ttl else None

    def take_job(self, call_id: uuid.UUID) -> str | None:
        item = self._jobs.pop(call_id, None)
        return item[1] if item is not None and self._clock() - item[0] <= self._ttl else None

    def take_person(self, call_id: uuid.UUID) -> tuple[str | None, str | None]:
        return self._people.pop(call_id, (None, None))

    def take_tone(self, call_id: uuid.UUID) -> str:
        return self.take_extras(call_id)[0]

    def take(self, call_id: uuid.UUID) -> str | None:
        item = self._items.pop(call_id, None)
        return item[1] if item is not None and self._clock() - item[0] <= self._ttl else None

    def drop(self, call_id: uuid.UUID) -> None:
        self._items.pop(call_id, None)
        self._questions.pop(call_id, None)
        self._extras.pop(call_id, None)
        self._people.pop(call_id, None)
        self._jobs.pop(call_id, None)
        self._sources.pop(call_id, None)


PENDING = PendingGoals()
LANGUAGES = ("en", "te", "hi", "kn", "ta", "ml", "mr")
# how Plivo's hangup callback ends a call that was never answered (CallStatus -> the call's state and end reason)
UNANSWERED = {"busy": ("busy", "busy"), "no-answer": ("no_answer", "no_answer"), "timeout": ("no_answer", "no_answer"), "failed": ("failed", "error"), "cancel": ("cancelled", "stopped"),
              "completed": ("failed", "error")}   # (completed with no media socket = it was answered but our side never took it: that is a failure of ours)


class OutboundRefused(Exception):
    """The gate (or the setup) said no. `reason` is one of the gate's closed words; the refusal is already on a `refused` call row."""

    def __init__(self, reason: str, free_minutes: dict[str, Any] | None = None, *, wallet_low: bool = False, kyc_pending: bool = False) -> None:
        super().__init__(reason)
        self.reason = reason
        self.kyc_pending = kyc_pending   # billing_blocked because the business is not verified yet (KYC_PER_CLIENT): the Owner is told `kyc_pending`
        self.wallet_low = wallet_low   # billing_blocked because the balance does not cover a minute at the plan's rate (BILLING_CHARGE_CALLS): the Owner is told `wallet_low`
        # `billing_blocked` for a business with its own free-minutes number (Customer Zero): {minutes, restarts_on}, so the answer to the Owner can say so in one plain sentence (None for every other refusal)
        self.free_minutes = free_minutes


class StartNotFree(OutboundRefused):
    """No start time was free for this call (app/telephony/call_start_gap.py): it is not dialled, and no row holds its person, because nothing was decided about the person or the workspace. A list or a rule tries it again."""

    def __init__(self) -> None:
        super().__init__("start_not_free")


class FactsUnread(StartNotFree):
    """Something the rules need could not be read (the database was slow or down). Never call now, and never say anything about the person either: a list or a rule tries them again."""


class OutboundRepo(Protocol):
    def line_for_tenant(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any] | None: ...
    def begin(self, token: str, tenant_id: uuid.UUID, purpose: str, language: str, refuse_reason: str | None = None, ai_disclosed: bool = True, **link: Any) -> uuid.UUID: ...
    def ringing(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, provider_call_id: str) -> None: ...
    def finish_unanswered(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, state: str, end_reason: str) -> None: ...
    def not_dialled(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, reason: str | None) -> None: ...
    def state(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID) -> dict[str, Any] | None: ...
    def proof(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any] | None: ...
    def set_proof(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID) -> None: ...
    def prospect(self, token: str, tenant_id: uuid.UUID, number: str) -> bool: ...
    def approved(self, token: str, tenant_id: uuid.UUID, kind: str, ref: uuid.UUID | None, number: str | None) -> bool: ...
    def facts(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, number: str) -> dict[str, Any]: ...
    def return_call_facts(self, token: str, tenant_id: uuid.UUID, incoming: uuid.UUID, number: str, keys: dict[str, Any], also: dict[str, Any]) -> dict[str, Any]: ...
    def return_call_dialled(self, token: str, tenant_id: uuid.UUID, incoming: uuid.UUID, call_id: uuid.UUID) -> bool: ...


class PostgrestOutboundRepo:
    """The database side, with the CALLER's token (an Owner's for a test call, the phone server's for the dialer)."""

    def __init__(self, rpc: RpcClient, provider: str = PROVIDER, *, wallet_enforced: bool = False, kyc_enforced: bool = False) -> None:
        self._kyc = kyc_enforced
        self._wallet = wallet_enforced   # BILLING_CHARGE_CALLS: an outbound call needs a minute of balance (or included minutes)
        self._rpc = rpc
        self._provider = provider   # the provider word of the calls and the line this repository places (plivo | voicelink)

    def line_for_tenant(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any] | None:
        out = self._rpc.call(token, "phone_line_for_tenant", {"p_tenant_id": str(tenant_id), "p_provider": self._provider})
        if not isinstance(out, dict):
            return None
        if self._kyc and out.get("kyc_pending") is True:
            out = {**out, "billing_blocked": True, "kyc_blocked": True}
        wallet = out.get("wallet")
        if self._wallet and isinstance(wallet, dict) and wallet.get("outbound_ok") is False:
            out = {**out, "billing_blocked": True, "wallet_low": True}
        return out

    def begin(self, token: str, tenant_id: uuid.UUID, purpose: str, language: str, refuse_reason: str | None = None, ai_disclosed: bool = True, **link: Any) -> uuid.UUID:
        """`link`: what ties the row to the world (16 Dec 2026): `contact_id` (so the weekly limit and `already_calling` can count it), `outreach_item_id` (the speed-to-lead item it answers: so the plan minutes are metered once and
        the worker's sweep finds it) and `sandbox` (False for a REAL call in live mode: the wallet is charged and the abandoned-call alarm counts it; every test and sandbox call stays True)."""
        body: dict[str, Any] = {"p_tenant_id": str(tenant_id), "p_direction": "outbound", "p_provider": self._provider, "p_sandbox": bool(link.get("sandbox", True)), "p_purpose": purpose, "p_language": language,
                                "p_ai_disclosed": bool(ai_disclosed), "p_refuse_reason": refuse_reason}
        if link.get("contact_id") is not None:
            body["p_contact_id"] = str(link["contact_id"])
        if link.get("outreach_item_id") is not None:
            body["p_outreach_item_id"] = str(link["outreach_item_id"])
        if link.get("task_id") is not None:   # the list ("Call people") the call belongs to: the worker's sweep writes the person's result from this row
            body["p_task_id"] = str(link["task_id"])
        out = self._rpc.object(token, "phone_call_begin", body)
        return uuid.UUID(str(out["id"]))

    def ringing(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, provider_call_id: str) -> None:
        self._rpc.call(token, "phone_call_update", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_state": "ringing", "p_provider_call_sid": provider_call_id})

    def finish_unanswered(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, state: str, end_reason: str) -> None:
        self._rpc.call(token, "phone_call_finish", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_state": state, "p_end_reason": end_reason})

    def not_dialled(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, reason: str | None) -> None:
        """The row of a call that was never dialled: refused with the reason, or (None) let go, so that its person simply waits again (migration 20261231998775)."""
        self._rpc.call(token, "phone_call_not_dialled", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id), "p_reason": reason})

    def state(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID) -> dict[str, Any] | None:
        out = self._rpc.call(token, "phone_call_state", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id)})
        return out if isinstance(out, dict) else None

    def proof(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any] | None:
        out = self._rpc.call(token, "call_back_proof", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id)})
        return out if isinstance(out, dict) else None

    def set_proof(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID) -> None:
        self._rpc.call(token, "phone_call_set_proof", {"p_tenant_id": str(tenant_id), "p_call_id": str(call_id)})

    def prospect(self, token: str, tenant_id: uuid.UUID, number: str) -> bool:
        return self._rpc.call(token, "prospect_no_ai_call", {"p_tenant_id": str(tenant_id), "p_number": number}) is True

    def approved(self, token: str, tenant_id: uuid.UUID, kind: str, ref: uuid.UUID | None, number: str | None) -> bool:
        return self._rpc.call(token, "call_approved", {"p_tenant_id": str(tenant_id), "p_kind": kind, "p_ref": str(ref) if ref else None, "p_number": number}) is True

    def visit(self, token: str, tenant_id: uuid.UUID, task_id: uuid.UUID, contact_id: uuid.UUID) -> dict[str, Any] | None:
        """{visited_on, asked_about, age_days} when this task is the call list of a visit upload that holds this person, else None (public.call_visit)."""
        out = self._rpc.call(token, "call_visit", {"p_tenant_id": str(tenant_id), "p_task_id": str(task_id), "p_contact_id": str(contact_id)})
        return dict(out) if isinstance(out, dict) else None

    def facts(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, number: str) -> dict[str, Any]:
        """Everything the gate needs about this call from the database in one answer (consent, STOP, archive, proof of request, prospect, counts, hours): the same for the sandbox and the live path."""
        return self._rpc.object(token, "call_facts", {"p_tenant_id": str(tenant_id), "p_lead_id": str(lead_id), "p_number": number})

    def return_call_facts(self, token: str, tenant_id: uuid.UUID, incoming: uuid.UUID, number: str, keys: dict[str, Any], also: dict[str, Any]) -> dict[str, Any]:
        """What the gate reads for the call back to a person who hung up (migration 20261231998839): `return_call_minutes` only when every condition of that kind holds now."""
        return self._rpc.object(token, "return_call_facts", {"p_tenant_id": str(tenant_id), "p_call_id": str(incoming), "p_phone": number, "p_keys": keys, "p_also": also})

    def return_call_dialled(self, token: str, tenant_id: uuid.UUID, incoming: uuid.UUID, call_id: uuid.UUID) -> bool:
        """Writes the proof (the incoming call) on the row of the call we are about to place. False: the person is not ours to call any more."""
        return self._rpc.call(token, "return_call_dialled", {"p_tenant_id": str(tenant_id), "p_call_id": str(incoming), "p_out_call_id": str(call_id)}) is True


class PlivoCaller(Protocol):
    def place_call(self, *, from_number: str, to_number: str, answer_url: str, hangup_url: str, ring_timeout: int = 30, time_limit: int = 180) -> str: ...
    def cancel_request(self, request_uuid: str) -> bool: ...
    def hang_up(self, call_uuid: str) -> bool: ...


@dataclass(frozen=True)
class PlacedCall:
    call_id: uuid.UUID
    provider_call_id: str
    state: str = "ringing"
    source_tag: str | None = None   # where the enquiry behind this call was sent (a speed-to-lead call only), for the opening


@dataclass(frozen=True)
class ReturnOf:
    """The keys of the person who hung up (app/suppression/keys.py): the database compares them, it cannot make them. The incoming call itself is the call's `approval_ref`."""

    keys: dict[str, Any]
    also: dict[str, Any]


@dataclass(frozen=True)
class _Checked:
    """What the rules said about one call at one moment (`reason` None: it may be placed), and what the call's row needs."""

    line: dict[str, Any] | None
    reason: str | None
    disclosed: bool
    source_tag: str | None
    facts: dict[str, Any] | None = None
    on_calls: int = 0   # the workspace's live calls
    unread: bool = False   # an answer the rules need could not be read: `reason` is then not to be believed about the person


@dataclass(frozen=True)
class _Written:
    """This call's own row, when the rules are asked again after it was written: the row is in the counts by now and must not count against itself."""

    call_id: uuid.UUID
    before: _Checked
    has_contact: bool

    def others(self, now: Any, before: Any) -> int:
        return max(int(before or 0), int(now or 0) - 1)

    def facts(self, now: dict[str, Any]) -> dict[str, Any]:
        was = self.before.facts or {}
        keys = ("calls_today", "weekly_calls", "active_to_number") if self.has_contact else ("calls_today",)   # (the last two count the calls of the contact on the row)
        return {**now, **{k: self.others(now.get(k), was.get(k)) for k in keys}}


def answer_query(call_id: uuid.UUID, tenant_id: uuid.UUID, language: str, purpose: str, kind: str) -> str:
    """The closed words and ids that tell the answer URL what this call is. No number, no name: Plivo signs the whole address, so it cannot be changed on the way."""
    return f"call={call_id}&tenant={tenant_id}&lang={language}&p={purpose}&k={kind}"


class PlivoOutbound:
    def __init__(self, *, api: PlivoCaller, repo: OutboundRepo, gate_settings: gate.Settings, public_base: str, active_calls: Callable[[], int] = lambda: 0,
                 clock: Callable[[], datetime] = lambda: datetime.now(UTC), max_call_s: int = 180, api_for: Callable[[dict[str, Any]], PlivoCaller | None] | None = None, id_key: bytes = b"",
                 provider: str = PROVIDER, lines: WorkspaceLines | None = None, active_for_tenant: Callable[[uuid.UUID], int] | None = None, do_not_contact: ExitCheck | None = None,
                 start_gap: CallStartGap | None = None, sign_in: Callable[[], object] | None = None) -> None:
        self._sign_in = sign_in   # any small question to the phone company that needs a valid login (it logs in when there is none or it has run out): asked BEFORE a start time is taken, so a slow login is never between it and the dial
        self._no_login = 0   # calls in a row that the login stopped
        self._start_gap = start_gap   # 1.2 seconds between two call starts of the account (the phone company takes one a second); None only in tests: app/telephony/wiring.py always gives it
        self._do_not_contact = do_not_contact   # asked before EVERY call (the number's own keys, not the contact): None = we cannot ask, so nothing is dialled
        self._lines, self._active_for = lines, active_for_tenant   # EXTRA_LINES: a call is placed only while the workspace has a free line of its own (both given, or neither)
        self.provider = provider   # "plivo" or "voicelink": the word on the calls' rows and the kind of line this placer needs (the REST client behind `api` is the only other difference)
        self._id_key = id_key or os.urandom(32)   # keys the ids of the test-number list (a plain hash of a phone number could be guessed back)
        self._api, self._repo, self._gate, self._base = api, repo, gate_settings, public_base.rstrip("/")
        self._api_for = api_for   # the REST client for a line that sits in a SUBACCOUNT (its own Auth ID and token); None or a None answer: the main account's
        self._active, self._clock, self._max_call_s = active_calls, clock, max_call_s

    def test_numbers(self) -> list[dict[str, str]]:
        """The sandbox list for the Owner's screen: a stable id and a masked form (country code and the last five digits). The full number is never returned."""
        items = []
        for number in sorted(self._gate.sandbox_numbers):
            key = hmac.new(self._id_key, number.encode(), hashlib.sha256).hexdigest()[:16]
            items.append({"id": key, "masked": f"{number[:3]} ••••• {number[-5:]}"})
        return items

    def may_ring(self, number: str) -> bool:
        """May a real call reach this number at all? The other rules (hours, consent, Do-Not-Call, limits) are checked at the moment of the call."""
        if self._gate.mode == "sandbox":
            return self.on_sandbox(number)
        return self._gate.mode == "live" and self._gate.live_confirmed and self._gate.outbound_real and normalise(number) is not None

    @staticmethod
    def _card_facts(purpose: str, facts: dict[str, Any], *, billing_ok: bool = True) -> gate.OutboundFacts:
        """The call facts of the database as the gate's own shape, for the approve card (a missing answer is the strict one, as at the call)."""
        return gate.OutboundFacts(
            number="", purpose=purpose, now=datetime.now(gate.IST), hours=gate.Hours(days=ALL_DAYS, from_minute=gate.WINDOW_FROM_MINUTE, to_minute=gate.WINDOW_TO_MINUTE), billing_ok=billing_ok,
            prospect=facts.get("prospect") is not False, proof_of_request=facts.get("proof") is True and facts.get("proof_source") != "purchase", suppressed=facts.get("suppressed") is True,
            visit_age_days=float(facts["visit_age_days"]) if facts.get("visit_age_days") is not None else None,
            enquiry_age_days=float(facts["enquiry_age_days"]) if facts.get("enquiry_age_days") is not None else None, registered_consent=facts.get("registered_consent") is True,
            calls_to_contact_this_week=int(facts.get("weekly_calls") or 0), weekly_limit=max(1, int(facts.get("weekly_limit") or 1)),
            recent_complaints=int(facts.get("complaints_10d") or 0), logged_complaints=int(facts.get("logged_complaints_10d") or 0),
            own_number_verified=facts.get("own_number_verified") is True, usage_ack=facts.get("usage_ack") is True, platform_paused=facts.get("platform_paused") is not False)

    def person_reason(self, purpose: str, facts: dict[str, Any]) -> str | None:
        """Why the gate would refuse THIS person whatever the hour (None: it would not). A sandbox asks nothing about the person: it rings only the numbers on its list."""
        if self._gate.mode != "live":
            return None
        refused = gate.person_refusal(self._card_facts(purpose, facts))
        return refused.reason if refused is not None else None

    def workspace_reason(self, token: str, tenant_id: uuid.UUID) -> str | None:
        """Why no call of this workspace could be placed now (None: calls can be placed inside the hours)."""
        line = self._repo.line_for_tenant(token, tenant_id)
        if line is None:
            return "no_own_number"
        facts = self._repo.facts(token, tenant_id, uuid.UUID(int=0), "")   # no person: only what is true of the workspace
        refused = gate.workspace_refusal(self._gate, self._card_facts("sales_followup", facts, billing_ok=not line.get("billing_blocked")))
        return refused.reason if refused is not None else None

    def can_test(self, token: str, tenant_id: uuid.UUID, number: str) -> bool:
        """Could the Owner's test call to this phone of their own be placed here (the hour aside)? Only in the sandbox, to a number on its list, from a line of the workspace. In the live mode the gate refuses even a call to
        oneself, because nobody asked for it in writing. It decides nothing: the gate still does."""
        return self._gate.mode == "sandbox" and self._gate.outbound and self.on_sandbox(number) and self._repo.line_for_tenant(token, tenant_id) is not None

    def on_sandbox(self, number: str) -> bool:
        """Is this phone on the deployment's sandbox list (the only numbers a real call may ring while the line is in sandbox mode)?"""
        normal = normalise(number)
        return normal is not None and normal in self._gate.sandbox_numbers

    def number_for_id(self, test_number_id: str) -> str | None:
        """The sandbox number behind an id from `test_numbers`, or None."""
        for number in self._gate.sandbox_numbers:
            if hmac.compare_digest(hmac.new(self._id_key, number.encode(), hashlib.sha256).hexdigest()[:16], test_number_id):
                return number
        return None

    def place(self, token: str, tenant_id: uuid.UUID, to_number: str, *, lead_id: uuid.UUID | None = None, approval_kind: gate.Approval | None = None, approval_ref: uuid.UUID | None = None, language: str = "en", purpose: str = TEST_PURPOSE, kind: str = "test", business: str = "the business", goal: str | None = None, tone: str | None = None, owner_test: bool = False, introduce: tuple[str, str | None] | None = None, person_name: str | None = None, person_gender: str | None = None, questions: tuple[dict[str, str], ...] = (), say_ai: bool = True, job: str | None = None, employee_id: uuid.UUID | None = None, contact_id: uuid.UUID | None = None, outreach_item_id: uuid.UUID | None = None, visit: dict[str, Any] | None = None,
              returning: ReturnOf | None = None, still_ok: Callable[[], None] | None = None) -> PlacedCall:
        """`still_ok`: a rule of the caller's own that must still hold after waiting for a start time (it raises when it does not)."""
        language = language if language in LANGUAGES else "en"
        if goal and kind == "test":
            kind = "goal"   # the owner typed what the call is for: not the plain line-check
        if kind == "test":
            language = "en"   # the line-check is English
        number = normalise(to_number)
        # what ties the call's row to the person and to the speed-to-lead item it answers; a REAL call in live mode is not a sandbox row (the wallet is charged, the abandoned-call alarm counts it); the Owner's own test call stays one
        link: dict[str, Any] = {}
        if contact_id is not None:
            link["contact_id"] = contact_id
        if outreach_item_id is not None:
            link["outreach_item_id"] = outreach_item_id
        if approval_kind == "task" and approval_ref is not None:
            link["task_id"] = approval_ref
        if self._gate.mode == "live" and approval_kind != "owner_test":
            link["sandbox"] = False
        # casual is selectable ONLY on the Owner's own test call (`owner_test`, set by the Owner-only route); a Lead Desk task call to a customer is respectful or friendly, whatever is asked
        use_tone = (tone if tone in tone_mod.TONES else tone_mod.DEFAULT_TONE) if owner_test else tone_mod.for_task_call(tone)
        # every rule is asked at the moment the call is placed: when the call had to wait for its start time, all of them are asked again (a stop, the end of the calling hours, a limit reached or the last credits spent in
        # the meantime end it here). Nothing is held while waiting, and normally no row of this call exists yet, so a process that dies while waiting leaves nothing behind.
        by_worker = approval_kind in ("task", "standing_rule", "plan", "return_call")   # a list, a rule, a batch: an answer that could not be read lets the person wait; it never closes them with a word about them

        def ask(written: _Written | None = None) -> _Checked:
            try:
                now = check(written)
            except RepositoryError as exc:
                if not by_worker:
                    raise
                log.warning("%s_outbound not placed: the rules could not be read (%s)", self.provider, exc.__class__.__name__)
                raise FactsUnread from None
            if now.unread and by_worker:
                log.warning("%s_outbound not placed: an answer the rules need could not be read", self.provider)
                raise FactsUnread
            return now

        def check(written: _Written | None) -> _Checked:
            return self._check(token, tenant_id, number, lead_id=lead_id, approval_kind=approval_kind, approval_ref=approval_ref, language=language, purpose=purpose, kind=kind, business=business, use_tone=use_tone, owner_test=owner_test,
                               introduce=introduce, say_ai=say_ai, job=job, visit=visit, written=written, returning=returning)

        checked, slot = ask(), None
        if checked.reason is None and self._start_gap is not None:
            checked, slot = self._start(ask, still_ok, ROW_WRITE_S, checked if self._signed_in() else None)
        if checked.reason is not None:
            try:
                self._refuse(token, tenant_id, purpose, language, checked, link)
            except RepositoryError as exc:
                self._not_written(exc, by_worker)
        line, source_tag = checked.line, checked.source_tag
        assert number is not None and line is not None  # noqa: S101 - _decide refused otherwise
        try:
            call_id = self._repo.begin(token, tenant_id, purpose, language, ai_disclosed=checked.disclosed, **link)   # (when only the answer was lost the row exists: it keeps its person taken until the clean-up lets it go)
        except RepositoryError as exc:
            self._not_written(exc, by_worker)
        if returning is not None:   # the proof of this kind: the incoming call, on the call's own row, before anything is dialled
            try:
                mine = approval_ref is not None and self._repo.return_call_dialled(token, tenant_id, approval_ref, call_id)
            except RepositoryError as exc:
                self._not_dialled(token, tenant_id, call_id, None)
                self._not_written(exc, by_worker)
            if not mine:
                self._not_dialled(token, tenant_id, call_id, "not_approved")
                raise OutboundRefused("not_approved")
        elif self._gate.mode == "live":
            try:
                self._repo.set_proof(token, tenant_id, call_id)   # the row keeps which request this call answers (the database finds it again)
            except RepositoryError as exc:
                self._not_dialled(token, tenant_id, call_id, None)
                self._not_written(exc, by_worker)
        if goal:
            PENDING.put(call_id, goal, use_tone, owner_test=owner_test, introduce=introduce, questions=questions)
            PENDING.keep_person(call_id, person_name, person_gender)
        PENDING.keep_job(call_id, job)   # (also a call with no typed goal: a standing rule's call)
        PENDING.keep_source(call_id, source_tag)
        PENDING.keep_employee(call_id, employee_id)
        query = answer_query(call_id, tenant_id, language, purpose, kind)
        api = (self._api_for(line) if self._api_for is not None else None) or self._api
        if slot is not None and not slot.in_time():   # writing the row was so slow that the start time is gone: dialling now could cost another call its start
            self._start_again(token, tenant_id, call_id, lambda: ask(_Written(call_id, checked, contact_id is not None)), still_ok)
        try:
            sid = api.place_call(from_number=str(line["number"]), to_number=number, answer_url=f"{self._base}/v1/telephony/{self.provider}/outbound-answer?{query}",
                                       hangup_url=f"{self._base}/v1/telephony/{self.provider}/hangup?{query}", time_limit=self._max_call_s)
        except PlivoError as exc:
            log.warning("%s_outbound place_failed reason=%s", self.provider, exc.reason)
            PENDING.drop(call_id)
            with suppress(RepositoryError):   # logged; the dial's own error is the one to tell
                self._after_dial(token, tenant_id, call_id, lambda: self._repo.finish_unanswered(token, tenant_id, call_id, "failed", "error"))
            raise
        if self._after_dial(token, tenant_id, call_id, lambda: self._repo.ringing(token, tenant_id, call_id, sid)) == "cancelled":
            self._cancelled_too_late(api, call_id, sid)
        log.info("plivo_outbound placed call_fp=%s", str(call_id)[:8])
        return PlacedCall(call_id, sid, source_tag=source_tag)

    def _signed_in(self) -> bool:
        """Makes sure the phone company's login is valid. True when it took no time worth mentioning, so what the rules said just before is still of this moment. A login that is refused, or a phone company that cannot be reached
        or says "too many requests", ends the call here (StartNotFree): nothing is written, nobody is called and the person of a list waits. A refused login is an ERROR line every time (the alert on error lines tells us)."""
        if self._sign_in is None:
            return True
        began = time.monotonic()
        try:
            self._sign_in()
        except PlivoError as exc:
            if exc.reason in ("auth", "unreachable"):
                self._no_login += 1
                log.log(logging.ERROR if exc.reason == "auth" or self._no_login >= LOGIN_TELL_AFTER else logging.WARNING, "%s_outbound not placed: no valid login at the phone company (%s), %d in a row", self.provider, exc.reason, self._no_login)
                raise StartNotFree from None
            log.info("%s_outbound the login was answered with %s", self.provider, exc.reason)   # it answered, and not with "log in again": the login is good
        self._no_login = 0
        return time.monotonic() - began < SIGN_IN_QUICK_S

    def _start(self, ask: Callable[[], _Checked], still_ok: Callable[[], None] | None, spare_s: float, checked: _Checked | None, *, until: float | None = None) -> tuple[_Checked, StartSlot]:
        """One start time for this call and what the rules say at it. `checked`: what they said a moment ago, good enough when nothing has to be waited for. Raises StartNotFree."""
        assert self._start_gap is not None  # noqa: S101
        for _ in range(START_TRIES):
            if until is not None and time.monotonic() > until:
                break
            slot = self._start_gap.reserve()   # for this call only, just before it is placed
            if slot is None:
                raise StartNotFree
            if checked is not None and not slot.must_wait and slot.in_time(spare_s):
                return checked, slot
            slot.wait()
            if still_ok is not None:
                still_ok()
            checked = ask()
            if checked.reason is not None or slot.in_time(spare_s):
                return checked, slot
        log.error("%s_outbound not placed: the rules took too long to read %s times", self.provider, START_TRIES)
        raise StartNotFree

    def _start_again(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, ask: Callable[[], _Checked], still_ok: Callable[[], None] | None) -> None:
        """The call's row is written and its start time has passed: a new start time and every rule again, for the SAME row. Returns when it may be dialled now; otherwise the row is closed as never dialled and this raises."""
        reason: str | None = None
        try:
            again, _ = self._start(ask, still_ok, 0.0, None, until=time.monotonic() + SECOND_WAIT_S)
            if again.reason is None:
                return
            reason = again.reason
            raise OutboundRefused(reason)
        except Exception as exc:
            PENDING.drop(call_id)
            self._not_dialled(token, tenant_id, call_id, reason)
            if isinstance(exc, RepositoryError):   # the rules could not be read: nobody was called, and that is not the person's fault
                raise StartNotFree from None
            raise

    def _not_written(self, exc: RepositoryError, by_worker: bool) -> NoReturn:
        """The call's row (or its proof, or its refusal) could not be written: nobody was called. For a list or a rule that is our own fault and no try of the person's; anybody else gets the error itself."""
        if not by_worker:
            raise exc
        log.warning("%s_outbound not placed: the call could not be written (%s)", self.provider, exc.__class__.__name__)
        raise FactsUnread from None

    def _after_dial(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, write: Callable[[], None]) -> str | None:
        """Writes what came of a dial, with three tries: a row that says nothing is let go after 15 minutes as never dialled, and its person could be called a second time.
        A write that did not go through because the row already says more (its answer was lost, or the phone company told us first that it rings, was answered or ended) is done: then that state is the answer."""
        for pause in AFTER_DIAL_PAUSES_S:
            time.sleep(pause)
            try:
                write()
                return None
            except RepositoryError as exc:
                last = exc
            with suppress(RepositoryError):   # (a state that cannot be read either: the next try)
                row = self._repo.state(token, tenant_id, call_id)
                if row is not None and row.get("state") not in (None, "queued", "refused"):   # refused = let go as never dialled: that is not what happened
                    return str(row["state"])
        log.error("%s_outbound what came of a dialled call could not be written (%s)", self.provider, last.__class__.__name__)
        raise last

    def _cancelled_too_late(self, api: PlivoCaller, call_id: uuid.UUID, sid: str) -> None:
        """The Owner cancelled between the last look at the row and the phone company's yes: ask it to stop the call. VoiceLink has no way to do that and answers False."""
        stopped = False
        with suppress(PlivoError):
            stopped = api.cancel_request(sid) or api.hang_up(sid)
        log.warning("%s_outbound cancelled while it was dialled call_fp=%s: %s", self.provider, str(call_id)[:8], "stopped at the phone company" if stopped else "the phone may still ring")

    def _not_dialled(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, reason: str | None) -> None:
        for last in (False, True):
            try:
                self._repo.not_dialled(token, tenant_id, call_id, reason)
                return
            except Exception as exc:  # noqa: BLE001 - only the class is logged: the row stays open, and an open row is never dialled again
                log.error("%s_outbound a call that was not dialled could not be closed%s (%s)", self.provider, " twice" if last else "", exc.__class__.__name__)

    def _check(self, token: str, tenant_id: uuid.UUID, number: str | None, *, lead_id: uuid.UUID | None, approval_kind: gate.Approval | None, approval_ref: uuid.UUID | None, language: str, purpose: str, kind: str, business: str, use_tone: str,
               owner_test: bool, introduce: tuple[str, str | None] | None, say_ai: bool, job: str | None, visit: dict[str, Any] | None,
               written: _Written | None = None, returning: ReturnOf | None = None) -> _Checked:
        """Every rule of a call, read now. It writes nothing. `written`: the call's own row exists already."""
        if written is not None:
            own = self._repo.state(token, tenant_id, written.call_id)
            if own is None or own.get("state") != "queued":   # the Owner ended it while it waited
                return _Checked(written.before.line, "not_approved", written.before.disclosed, written.before.source_tag)
        line = self._repo.line_for_tenant(token, tenant_id)
        # the facts of THIS call, from the database, the same for the sandbox and the live path (planner, 19 Nov 2026): consent, STOP, archive, the person's own request, the counts, the hours. The owner's own phone in a
        # sandbox is exempt (a call to oneself); a call with no lead has no facts, so nobody is contacted on a guess; an answer we could not read is a refusal.
        sandbox_own = self._gate.mode == "sandbox" and number is not None and number in self._gate.sandbox_numbers
        facts: dict[str, Any] | None = None
        facts_unread = False
        if approval_kind == gate.RETURN_CALL:   # a person who hung up: facts of their own, in the sandbox too (its list says only which phones may ring)
            sandbox_own = False
            if returning is not None and approval_ref is not None and number is not None and line is not None and self._gate.mode != "off":
                try:
                    facts = self._repo.return_call_facts(token, tenant_id, approval_ref, number, returning.keys, returning.also)
                except Exception as exc:  # noqa: BLE001 - fail closed, never into the caller
                    log.warning("plivo_outbound return call facts not read: %s", exc.__class__.__name__)
                    facts_unread = True
        elif lead_id is not None and number is not None and line is not None and self._gate.mode != "off" and not sandbox_own:
            try:
                facts = self._repo.facts(token, tenant_id, lead_id, number)
            except Exception as exc:  # noqa: BLE001 - fail closed, never into the caller
                log.warning("plivo_outbound facts not read: %s", exc.__class__.__name__)
                facts_unread = True
        if visit is not None and approval_kind == "task" and facts is not None:   # only a call of the visit upload's own list carries it (public.call_visit)
            facts = {**facts, "visit_age_days": visit.get("age_days")}
        if written is not None and facts is not None:
            facts = written.facts(facts)
        proof = None   # a LIVE call-back needs a request the person made (owner, 18 Nov 2026): found by the database from the lead's contact; the sandbox does not ask
        if self._gate.mode == "live":
            # a purchase alone never allows an automatic call (owner, 30 Nov 2026), also from a database that still names it
            proof = bool(facts is not None and facts.get("proof") is True and facts.get("proof_source") != "purchase")
        unread = facts_unread
        prospect = False   # a Lead Finder prospect is never called (every mode); an answer we could not get counts as yes
        if number is not None and line is not None and self._gate.mode != "off":
            try:
                prospect = self._repo.prospect(token, tenant_id, number)
            except Exception as exc:  # noqa: BLE001 - fail closed, never into the caller
                log.warning("plivo_outbound prospect check not read: %s", exc.__class__.__name__)
                prospect = unread = True
        approved = False   # the Owner's approval of THIS call (their own press, an approved task, a rule that is on, an approved batch, for THIS person's number): found by the database, never assumed; no kind given = not approved
        if approval_kind == gate.RETURN_CALL:   # the business's own switch and the person taken for this call, read with the facts
            approved = facts is not None and facts.get("approved") is True
        elif approval_kind is not None and number is not None and line is not None and self._gate.mode != "off":
            try:
                approved = self._repo.approved(token, tenant_id, approval_kind, approval_ref, number)
            except Exception as exc:  # noqa: BLE001 - an answer we could not get is a refusal (a refused row with its closed word), never an escape into the caller
                log.warning("plivo_outbound approval not read: %s", exc.__class__.__name__)
                unread = True
        workspace: tuple[int, int] | None = None   # (the workspace's lines, its calls live now): the plain reason a call is refused when every line is on a call
        if self._lines is not None and self._active_for is not None and line is not None and self._gate.mode != "off":
            total = self._lines.total(tenant_id)
            if total is not None:
                on_calls = self._active_for(tenant_id)
                workspace = (total, on_calls if written is None else written.others(on_calls, written.before.on_calls))
        # the call's row says truthfully whether its opening mentions the AI (a call placed with the mention off is marked)
        intro = introduce_mod.Introduce(introduce[0], introduce[1]) if owner_test and introduce else None   # (the opening that is really spoken: inbound_routes.call_opening reads the same choice, for the Owner's own test call only)
        # speed to lead only: "the enquiry you sent on our website" is true of a call-back to a lead, not of a reminder or a re-engagement; the source is the one of the person's own request (`proof_source` of the call facts: the form, lead ad or portal they used), the same the gate found
        source_tag = None
        if job == "speed_to_lead" and not owner_test:
            named = facts.get("proof_source") if facts is not None else None
            source_tag = named if isinstance(named, str) and named else ANY_ENQUIRY if sandbox_own else None
        if visit is not None and approval_kind == "task":
            source_tag = visit_tag(str(visit.get("asked_about") or ""))   # the opening says why we call: what they asked at the shop
        disclosed = gate.has_ai_disclosure(self._opening(kind, language, use_tone, business, say_ai, intro, source_tag)) or (intro is not None and introduce_mod.phrase(language, intro) is not None)
        # the do-not-contact list, asked by the number itself: for every call, the Owner's own sandbox phone included (a listed number is never rung)
        listed = "clear"
        if number is not None and line is not None and self._gate.mode != "off":
            listed = self._do_not_contact(token, tenant_id, number) if self._do_not_contact is not None else "unknown"
        reason = "suppressed" if listed == "listed" else self._decide(number, purpose, language, kind, business, have_line=line is not None, workspace=workspace, tone=use_tone, billing_ok=not (line or {}).get("billing_blocked"), proof=proof, prospect=prospect, approval=approval_kind if approved else None, facts=facts, facts_unread=facts_unread, say_ai=say_ai)
        if reason is None and listed != "clear":
            unread = True
            reason = "dnd_unknown"   # we could not ask the list: no call (the closed word for "could not check do-not-disturb")
        return _Checked(line, reason, disclosed, source_tag, facts, workspace[1] if workspace else 0, unread=unread and listed != "listed" and reason != "bad_number")   # (a listed number and a number that is none are known without the rest)

    def _refuse(self, token: str, tenant_id: uuid.UUID, purpose: str, language: str, checked: _Checked, link: dict[str, Any]) -> NoReturn:
        reason, line = str(checked.reason), checked.line
        self._repo.begin(token, tenant_id, purpose, language, refuse_reason=reason, ai_disclosed=checked.disclosed, **link)   # the refusal is recorded, with its closed word (and the item it was for)
        free = (line or {}).get("free_minutes")
        raise OutboundRefused(reason, free if reason == "billing_blocked" and isinstance(free, dict) else None, wallet_low=reason == "billing_blocked" and bool((line or {}).get("wallet_low")), kyc_pending=reason == "billing_blocked" and bool((line or {}).get("kyc_blocked")))

    def cancel(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID) -> str:
        """End a call WE placed that is still ringing (or queued): ask Plivo to cancel it (by the request uuid, else as a call), then close the row as `cancelled`. Returns `cancelled`, or `not_ringing` when the row is not
        a Plivo outbound call in a ringing state (it was answered, or it already ended: nothing is done). A Plivo that no longer knows the call counts as cancelled (it ended on its own). A Plivo that cannot be reached raises PlivoError."""
        state = self._repo.state(token, tenant_id, call_id)
        if state is None or state.get("direction") != "outbound" or state.get("provider") != self.provider or state.get("state") not in ("queued", "ringing"):
            return "not_ringing"
        sid = str(state.get("provider_call_sid") or "")
        if sid:
            line = self._repo.line_for_tenant(token, tenant_id)
            api = (self._api_for(line) if self._api_for is not None and line is not None else None) or self._api
            if not api.cancel_request(sid):
                api.hang_up(sid)   # (answered in the meantime, or a call id rather than a request id)
        self._repo.finish_unanswered(token, tenant_id, call_id, "cancelled", "stopped")
        log.info("plivo_outbound cancelled call_fp=%s", str(call_id)[:8])
        return "cancelled"

    @staticmethod
    def _opening(kind: str, language: str, tone: str, business: str, say_ai: bool, introduce: object | None = None, source_tag: str | None = None) -> str:
        """The words this call would open with (the gate's check and the call row read the same ones). `introduce`: the Owner's own introduction wording of an own test call, which always says "AI assistant" (2 Dec 2026: the row said not disclosed for a call that opened "...తరఫున AI assistant ని")."""
        return persona.opening_line(language, business=business, assistant=None, customer=None, owner_line=opening_for(kind, language, tone, introduce, say_ai, source_tag), inbound=False, mention_ai=say_ai)

    def _decide(self, number: str | None, purpose: str, language: str, kind: str, business: str, *, have_line: bool, workspace: tuple[int, int] | None = None, tone: str = tone_mod.DEFAULT_TONE, approval: gate.Approval | None = None, billing_ok: bool = True, proof: bool | None = None, prospect: bool = False, facts: dict[str, Any] | None = None, facts_unread: bool = False, say_ai: bool = True) -> str | None:
        if number is None:
            return "bad_number"
        if not have_line:
            return "no_such_line"
        returning = purpose == gate.RETURN_CALL
        own = not returning and self._gate.mode == "sandbox" and number in self._gate.sandbox_numbers   # an owner's own phone: the only consent a SANDBOX call has (a test call to oneself). `live` has no consent path yet: it refuses (no_consent)
        opening = self._opening(kind, language, tone, business, say_ai)
        hours = gate.Hours(days=ALL_DAYS, from_minute=gate.WINDOW_FROM_MINUTE, to_minute=gate.WINDOW_TO_MINUTE)
        extra: dict[str, Any] = {}
        if facts is not None and not own:
            row_hours = facts.get("hours")
            if isinstance(row_hours, dict) and isinstance(row_hours.get("days"), list):
                hours = gate.Hours(days=[int(d) for d in row_hours["days"]], from_minute=int(row_hours.get("from_minute", gate.WINDOW_FROM_MINUTE)), to_minute=int(row_hours.get("to_minute", gate.WINDOW_TO_MINUTE)))
            extra = {"can_contact": facts.get("can_contact") is True, "suppressed": facts.get("suppressed") is True, "erased_or_archived": facts.get("erased_or_archived") is True,
                     "calls_to_contact_this_week": int(facts.get("weekly_calls") or 0), "weekly_limit": max(1, int(facts.get("weekly_limit") or 1)), "calls_today": int(facts.get("calls_today") or 0),
                     "minutes_today": float(facts.get("minutes_today") or 0), "holidays": tuple(str(h) for h in (facts.get("holidays") or [])), "active_calls_to_number": int(facts.get("active_to_number") or 0), "recent_complaints": int(facts.get("complaints_10d") or 0),
                     "visit_age_days": float(facts["visit_age_days"]) if facts.get("visit_age_days") is not None else None,
                     **({"return_call_minutes": float(facts["return_call_minutes"]) if facts.get("return_call_minutes") is not None else None} if returning else {}),
                     "enquiry_age_days": float(facts["enquiry_age_days"]) if facts.get("enquiry_age_days") is not None else None, "registered_consent": facts.get("registered_consent") is True,
                     "own_number_verified": facts.get("own_number_verified") is True, "usage_ack": facts.get("usage_ack") is True, "logged_complaints": int(facts.get("logged_complaints_10d") or 0),
                     "platform_paused": facts.get("platform_paused") is not False,   # fail closed: only an explicit false lets a live call go
                     "daily_cap": _daily_cap(facts)}
        out_facts = gate.OutboundFacts(number=number, purpose=purpose, now=self._clock(), hours=hours,
                                       approval=approval, approval_valid=True, **{"can_contact": own, "dnd": "no" if own else "unknown", **extra}, opening_line=opening, say_ai=say_ai, active_calls_total=self._active(),
                                       billing_ok=billing_ok, proof_of_request=proof, prospect=prospect,
                                       workspace_lines=workspace[0] if workspace else None, active_calls_workspace=workspace[1] if workspace else 0)
        if returning:
            out_facts = replace(out_facts, allowed_purposes=(gate.RETURN_CALL,))   # (no list of purposes a business can set holds this kind)
        decision = gate.check_outbound(self._gate, out_facts)
        return decision.reason if isinstance(decision, gate.Refused) else None


def finish_after_hangup(repo: OutboundRepo, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, call_status: str) -> str | None:
    """Plivo's hangup callback for an OUTBOUND call: if the call row is still queued or ringing (nobody answered, or our side never took it), end it with the matching state. A call that was answered and ran
    through the media socket is finished by the call session itself, so it is left alone. Returns the state it set, or None."""
    state = repo.state(token, tenant_id, call_id)
    if state is None or state.get("state") not in ("queued", "ringing"):
        return None
    mapped = UNANSWERED.get(call_status.lower(), ("failed", "error"))
    repo.finish_unanswered(token, tenant_id, call_id, mapped[0], mapped[1])
    return mapped[0]


# an outreach item belongs to a standing rule or to an approved batch; any other kind is refused (not guessed as a batch)
_APPROVAL_OF: dict[str, gate.Approval] = {"rule": "standing_rule", "batch": "plan", "plan": "plan"}


def _uuid_or_none(value: Any) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value)) if value else None
    except ValueError:
        return None


class PlivoDialer:
    """The outreach worker's `Dialer` (app/outreach/runner.py) on Plivo: place the call through `PlivoOutbound` (so the gate decides), then wait for its row to finish and answer the way `DialResult` wants.
    It blocks for the length of the call, so `max_wait_s` must stay under the worker task's timeout; a call still running then is hung up by Plivo's own `time_limit`. Not wired into the worker until the
    owner decides (OUTREACH_DIALER stays `fake`); real calls only to numbers on the sandbox list."""

    def __init__(self, outbound: PlivoOutbound, repo: OutboundRepo, token: Callable[[], str], *, max_wait_s: float = 100.0, poll_s: float = 2.0, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic, say_ai_for: Callable[[str, uuid.UUID, str | None], bool] | None = None) -> None:
        self._outbound, self._repo, self._token, self._max_wait, self._poll, self._sleep, self._clock = outbound, repo, token, max_wait_s, poll_s, sleep, clock
        self._say_ai_for = say_ai_for   # the resolved "Say 'AI assistant' when greeting" for the job; without it the call says it (the strict side)

    def start(self, call: dict[str, Any]) -> PlacedCall:
        """Place the call and return at once (no waiting): the row carries the contact and the item, and the worker's sweep writes the item's result when the call has ended (scheduler_outreach_collect).
        Raises OutboundRefused (the gate said no: its row is already written with the closed word) or PlivoError (the provider did not take it)."""
        tenant = uuid.UUID(str(call["tenant_id"]))
        token = self._token()
        job = "speed_to_lead" if call.get("owner_kind") == "rule" else None
        say_ai = True
        if self._say_ai_for is not None:
            try:
                say_ai = bool(self._say_ai_for(token, tenant, job))
            except Exception as exc:  # noqa: BLE001 - only the class is logged; an unreadable setting says it is an AI, as everywhere
                log.warning("plivo_dialer greeting setting lookup failed %s", exc.__class__.__name__)
        return self._outbound.place(token, tenant, str(call.get("phone") or ""), lead_id=_uuid_or_none(call.get("lead_id")), approval_kind=_APPROVAL_OF.get(str(call.get("owner_kind"))), approval_ref=_uuid_or_none(call.get("item_id")),
                                    language=str(call.get("language") or "en"), purpose="sales_followup", kind="task", say_ai=say_ai, job=job, contact_id=_uuid_or_none(call.get("contact_id")), outreach_item_id=_uuid_or_none(call.get("item_id")))

    def dial(self, call: dict[str, Any]) -> Any:
        from app.outreach.runner import DialResult

        tenant = uuid.UUID(str(call["tenant_id"]))
        language = str(call.get("language") or "en")
        token = self._token()
        job = "speed_to_lead" if call.get("owner_kind") == "rule" else None   # a standing rule is the speed-to-lead job; a batch is no job's
        say_ai = True
        if self._say_ai_for is not None:
            try:
                say_ai = bool(self._say_ai_for(token, tenant, job))
            except Exception as exc:  # noqa: BLE001 - only the class is logged; an unreadable setting says it is an AI, as everywhere
                log.warning("plivo_dialer greeting setting lookup failed %s", exc.__class__.__name__)
                say_ai = True
        try:
            placed = self._outbound.place(token, tenant, str(call.get("phone") or ""), lead_id=_uuid_or_none(call.get("lead_id")), approval_kind=_APPROVAL_OF.get(str(call.get("owner_kind"))), approval_ref=_uuid_or_none(call.get("item_id")), language=language, purpose="sales_followup", kind="task", say_ai=say_ai, job=job)
        except (OutboundRefused, PlivoError):
            return DialResult("failed")
        deadline = self._clock() + self._max_wait
        state: dict[str, Any] | None = None
        while self._clock() < deadline:
            state = self._repo.state(token, tenant, placed.call_id)
            if state is not None and state.get("state") not in ("queued", "ringing", "in_progress"):
                break
            self._sleep(self._poll)
        if state is None or state.get("state") in ("queued", "ringing", "in_progress"):
            return DialResult("failed")
        minutes = round((state.get("duration_s") or 0) / 60, 1)
        end = str(state.get("state"))
        if end in ("no_answer", "busy", "failed"):
            return DialResult(end, 0.0)
        if end == "voicemail":
            return DialResult("voicemail", minutes)
        outcome = {k: state[k] for k in ("outcome", "category", "captured", "callback_at", "qualification") if state.get(k)}   # `qualification`: the job's rule applied by code to the call's answers (docs/contracts/qualification.md); the database keeps it only from this worker
        return DialResult("connected", minutes, outcome or None, stop=state.get("category") in ("do_not_call", "wrong_number"))
