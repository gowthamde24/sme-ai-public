"""The gate: nothing is dialled and nothing is answered unless every rule here says yes (job phone-calls part 1, owner brief 31 Oct 2026). Pure code: the caller gathers the facts from the database and the settings, this
function decides, and the reason of a refusal is a closed word that is stored on the call row. No clock is read here (`now` is given), no network, no randomness: a test pins each rule.

The order below is the order of the checks; the first refusal wins, so the reason says the first thing to fix. The strictest reading is built in (owner has not had the lawyer's answers yet, docs-private/pre-pilot-checklist.md):
the AI says it is an AI first, calls only 10:00 to 21:00 India time, respects DND, stops at once on request, records nothing."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import re
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from app.connectors.phone import normalise

log = logging.getLogger("app.telephony.gate")
IST = ZoneInfo("Asia/Kolkata")
WINDOW_FROM_MINUTE = 10 * 60   # the window for promotional calls, 10:00 to 21:00 IST (the lawyer's written opinion, 25 Nov 2026: not 09:00); applied to every outbound call
WINDOW_TO_MINUTE = 21 * 60

Mode = Literal["off", "sandbox", "live"]
Dnd = Literal["yes", "no", "unknown"]
Purpose = Literal["sales_followup", "payment_reminder", "admission_followup", "visit_reminder", "event_reminder", "return_call"]
Approval = Literal["plan", "standing_rule", "task", "owner_test", "return_call"]

# which purposes are promotional (sales) and which are transactional (about something the person already has with the business). ASSUMPTION until the owner's lawyer answers (job-phone-calls.md, Needs owner 2):
# the stricter class is used whenever in doubt.
PROMOTIONAL: frozenset[str] = frozenset({"sales_followup", "admission_followup"})
TRANSACTIONAL: frozenset[str] = frozenset({"payment_reminder", "visit_reminder", "event_reminder"})

# the lawyer's written opinion (25 Nov 2026): an enquiry supports contact for SEVEN days (an application, such as an admission, three months); a Consent Registrar id has no such age
ENQUIRY_DAYS = 7
VISIT_DAYS = 7   # the day of the visit is day 0; the last call day is the seventh day after it (India dates)
APPLICATION_ENQUIRY_DAYS = 92
APPLICATION_PURPOSES: frozenset[str] = frozenset({"admission_followup"})
LOGGED_COMPLAINT_PAUSE_AT = 5   # complaints recorded for the workspace (to the business, via the telecom provider, to the regulator): 5 in 10 days pauses its outbound calls (Today warns at 3)
COMPLAINT_PAUSE_AT = 2   # 21 Nov 2026: outbound AI calls pause at this many people asking us to stop in 10 days; lifts by itself
# HUNG_UP_AUTO_CALL (25 Dec 2026, off by default): the ONE call back to a person who rang this business themselves and hung up or could not get through. A kind of its own: in neither set above (so the stricter class), and no other
# purpose or approval may carry its proof (`return_call_minutes`). See docs/contracts/hung-up-auto-call.md
RETURN_CALL = "return_call"
RETURN_CALL_MINUTES = 120
AI_MARK = re.compile(r"\bAI\b|ఏఐ|एआई|ಎಐ|ஏஐ|എഐ")


@dataclass(frozen=True)
class Allowed:
    """The call may go ahead. `promotional` tells the rest of the call (the opening line, the stop rules) which class it is."""

    promotional: bool


@dataclass(frozen=True)
class Refused:
    reason: str   # a closed word; see REASONS


REASONS: tuple[str, ...] = (
    "telephony_off", "live_not_confirmed", "bad_number", "not_on_sandbox_list", "not_approved", "workspace_paused", "billing_blocked", "purpose_not_allowed", "school_rule",
    "outside_window", "outside_hours", "holiday", "weekly_limit", "daily_cap", "minutes_cap", "no_consent", "suppressed", "erased_or_archived", "dnd", "dnd_unknown", "no_ai_disclosure",
    "already_calling", "too_many_calls", "no_proof_of_request", "prospect_no_ai_call", "complaints_pause",
    "enquiry_too_old", "outbound_not_real", "no_own_number", "usage_not_accepted", "outbound_paused_by_staff",
    "inbound_off", "no_such_line", "blocked_caller",
    "trial_not_sandbox", "trial_account", "trial_app_id", "trial_busy", "trial_day_limit",
)


@dataclass(frozen=True)
class Settings:
    """The deployment's switches (config)."""

    mode: Mode = "off"
    live_confirmed: bool = False
    sandbox_numbers: frozenset[str] = frozenset()   # +91... forms; the only numbers a sandbox call may ring
    shop_numbers: frozenset[str] = frozenset()   # the shop's own mobiles: a caller showing one of them is a forward that hid the real number (app/telephony/caller_guard.py)
    max_concurrent: int = 2
    # 28 Nov 2026 (owner: "remove time constraints for now, for testing"): in SANDBOX mode only, a number on the sandbox list ignores the calling hours (10:00-21:00, the workspace's hours, holidays). It is
    # ignored in every other mode, so it can never weaken a live call. Consent, STOP, do-not-call, the sandbox list and the limits stay. Remove it before the real-data gate (2 Dec).
    sandbox_ignores_hours: bool = False
    outbound: bool = True   # False (TELEPHONY_OUTBOUND unset): an inbound-only deployment; every outbound call is refused as telephony_off
    return_calls: bool = False   # HUNG_UP_AUTO_CALL (with HUNG_UP_CALL_BACK): the kind of call RETURN_CALL exists at all; False = refused as not_approved
    outbound_real: bool = False   # OUTBOUND_REAL, the global kill switch in front of every non-sandbox outbound call (off until the telecom provider has answered); never read in sandbox mode


def hours_bypassed(settings: Settings) -> bool:
    """True only in sandbox mode with the switch on. Live (and off) never bypass anything."""
    return settings.mode == "sandbox" and settings.sandbox_ignores_hours


@dataclass(frozen=True)
class Hours:
    days: Collection[int]   # Monday = 1 .. Sunday = 7
    from_minute: int
    to_minute: int


@dataclass(frozen=True)
class OutboundFacts:
    """Everything the gate needs to know about ONE planned outbound call. The caller fills it in from the database; nothing here is a guess."""

    number: str
    purpose: str
    now: datetime
    hours: Hours
    holidays: Collection[str] = field(default_factory=tuple)   # ISO dates the workspace never calls on
    approval: Approval | None = None      # which approved thing this call belongs to (None: nothing approved it)
    approval_valid: bool = False          # the plan's hash still matches / the rule is still on
    workspace_paused: bool = False
    billing_ok: bool = True
    prospect: bool = False                # a Lead Finder prospect that has not made a request: the AI NEVER calls it, in any mode (owner, 18 Nov 2026; TRAI promotional-call directions)
    proof_of_request: bool | None = None   # live only: the person asked for this call (a written/digital request within 7 days; never a purchase alone (30 Nov 2026); TRAI Third Amendment); None = not asked (sandbox)
    recent_complaints: int = 0            # customers who asked us to stop on or after our call or WhatsApp in the last 10 days (app.outbound_complaints)
    allowed_purposes: Collection[str] = field(default_factory=lambda: tuple(PROMOTIONAL | TRANSACTIONAL))
    is_school: bool = False
    calls_to_contact_this_week: int = 0
    weekly_limit: int = 1
    calls_today: int = 0
    daily_cap: int | None = None
    minutes_today: float = 0.0
    minutes_cap: float | None = None
    can_contact: bool = False             # app.can_contact(contact, 'phone') for this purpose
    suppressed: bool = False              # on the STOP list
    erased_or_archived: bool = False
    dnd: Dnd = "unknown"                  # the lead flag, else the provider's live answer, else unknown
    opening_line: str = ""
    say_ai: bool = True                   # the RESOLVED setting "Say 'AI assistant' when greeting" (app/opening/greeting.py): true = the opening must say it is an AI; false (the owner's default) = the name only, nothing required
    active_calls_to_number: int = 0
    active_calls_total: int = 0
    workspace_lines: int | None = None    # EXTRA_LINES: the lines THIS workspace has (2 for each number + the extra lines it bought); None = not counted per workspace (the deployment's limit alone)
    active_calls_workspace: int = 0       # the calls this workspace has live now
    # the lawyer's opinion (25 Nov 2026): who the person is and what the workspace has accepted
    visit_age_days: float | None = None   # RC-VISIT1 (21 Dec 2026): days since the visit the SHOP confirmed for this person, set only for a call of that upload's own list and only with VISIT_CALLS on; None = nothing of the kind
    return_call_minutes: float | None = None   # a RETURN_CALL only: minutes since this person rang this business's number and was not served, from public.return_call_facts; None = any of its conditions does not hold
    enquiry_age_days: float | None = None  # age of the newest written/digital enquiry of this person (up to 92 days); None = none found
    registered_consent: bool = False      # a Consent Registrar id is recorded for this person's phone consent
    own_number_verified: bool = False     # the workspace has its OWN KYC-verified number (Model B)
    usage_ack: bool = False               # the Owner accepted the "how you will use this number" statement (dated)
    logged_complaints: int = 0            # complaints recorded for this workspace in the last 10 days
    platform_paused: bool = False         # staff paused all real outbound (ops.outbound_controls, read with the call facts; the caller sets it TRUE when the answer is missing: fail closed)


def return_call_refusal(f: OutboundFacts) -> Refused | None:
    """None for the one call back to a person who rang this business within the last two hours and was not served. Everything else that says it is one, or carries its proof, is refused."""
    if f.purpose != RETURN_CALL or f.approval != "return_call" or f.return_call_minutes is None:
        return Refused("no_proof_of_request")
    return None if 0 <= f.return_call_minutes <= RETURN_CALL_MINUTES else Refused("enquiry_too_old")


def is_return_call(f: OutboundFacts) -> bool:
    return f.purpose == RETURN_CALL or f.approval == "return_call" or f.return_call_minutes is not None


def enquiry_refusal(f: OutboundFacts) -> Refused | None:
    """None when the person is a KNOWN lead: a Consent Registrar id (no age), or a written/digital enquiry within 7 days (3 months for an application, such as an admission). Otherwise the plain reason: the enquiry is too old, or there is none."""
    if is_return_call(f):   # its own proof and nothing else: neither a consent id nor an enquiry makes such a call
        return return_call_refusal(f)
    if f.registered_consent:
        return None
    if f.visit_age_days is not None:   # the owner's line RC-VISIT1: the shop confirmed that this person visited or spoke to it and agreed to a call; 7 days, and only this list's call carries it
        return None if 0 <= f.visit_age_days <= VISIT_DAYS else Refused("enquiry_too_old")
    if f.enquiry_age_days is not None:
        limit = APPLICATION_ENQUIRY_DAYS if f.purpose in APPLICATION_PURPOSES else ENQUIRY_DAYS
        if f.enquiry_age_days <= limit:
            return None
    elif f.proof_of_request is True:   # the database's own 7-day proof (older callers that carry no age)
        return None
    return Refused("enquiry_too_old" if f.enquiry_age_days is not None else "no_proof_of_request")


def person_refusal(f: OutboundFacts) -> Refused | None:
    """The rules about the PERSON alone, in the live mode, in the order check_outbound asks them (21 Dec 2026): what the approve card of a call list counts with. It decides nothing: check_outbound still decides every call when it is placed."""
    if f.prospect:
        return Refused("prospect_no_ai_call")
    refusal = enquiry_refusal(f)
    if refusal is not None:
        return refusal
    if f.calls_to_contact_this_week >= f.weekly_limit:
        return Refused("weekly_limit")
    if f.suppressed:
        return Refused("suppressed")
    return None


def workspace_refusal(settings: Settings, f: OutboundFacts) -> Refused | None:
    """The live rules about the deployment and the WORKSPACE: why no person of any list could be called now (the hours and the day's limit are not here: they only make people wait)."""
    if settings.mode == "off" or not settings.outbound or (settings.mode == "live" and not (settings.live_confirmed and settings.outbound_real)):
        return Refused("telephony_off")
    if settings.mode != "live":
        return None
    if f.platform_paused:
        return Refused("outbound_paused_by_staff")
    if not f.billing_ok:
        return Refused("billing_blocked")
    if f.recent_complaints >= COMPLAINT_PAUSE_AT or f.logged_complaints >= LOGGED_COMPLAINT_PAUSE_AT:
        return Refused("complaints_pause")
    if not f.own_number_verified:
        return Refused("no_own_number")
    if not f.usage_ack:
        return Refused("usage_not_accepted")
    return None


def is_promotional(purpose: str) -> bool:
    """Anything not known to be transactional counts as promotional (the stricter class)."""
    return purpose not in TRANSACTIONAL


def has_ai_disclosure(line: str) -> bool:
    return bool(AI_MARK.search(line))


def check_outbound(settings: Settings, f: OutboundFacts) -> Allowed | Refused:
    if settings.mode == "off" or not settings.outbound:
        return Refused("telephony_off")
    if f.prospect:
        return Refused("prospect_no_ai_call")   # before anything else about the call: a prospect is reached by the owner personally
    if settings.mode == "live" and not settings.live_confirmed:
        return Refused("live_not_confirmed")
    if settings.mode == "live" and not settings.outbound_real:
        return Refused("outbound_not_real")   # the global kill switch: no real outbound call until the telecom provider's answer is in
    if settings.mode == "live" and f.platform_paused:
        return Refused("outbound_paused_by_staff")   # the instant pause of the staff owner (no deploy): nothing real goes out while it is on
    number = normalise(f.number)
    if number is None:
        return Refused("bad_number")
    if settings.mode == "sandbox" and number not in settings.sandbox_numbers:
        return Refused("not_on_sandbox_list")
    if f.approval is None or not f.approval_valid:
        return Refused("not_approved")
    if is_return_call(f):   # in every mode, also in the sandbox
        if not settings.return_calls:
            return Refused("not_approved")
        refusal = return_call_refusal(f)
        if refusal is not None:
            return refusal
    if f.workspace_paused:
        return Refused("workspace_paused")
    if not f.billing_ok:
        return Refused("billing_blocked")
    if f.recent_complaints >= COMPLAINT_PAUSE_AT or f.logged_complaints >= LOGGED_COMPLAINT_PAUSE_AT:
        return Refused("complaints_pause")   # TRAI suspends outgoing calls at 3 complaints in 10 days (with a spam flag) or 5: we pause at 2 and tell the owner
    if settings.mode == "live":
        refusal = enquiry_refusal(f)
        if refusal is not None:
            return refusal   # a call needs a request the person made in writing (owner, 18 Nov 2026) and the opinion's age limit: imported lists, typed-in leads and a business's own statement never count
    if settings.mode == "live" and not f.own_number_verified:
        return Refused("no_own_number")   # a real outbound call goes out only on the workspace's OWN verified number; the shared number stays limited to the owner's test numbers
    if settings.mode == "live" and not f.usage_ack:
        return Refused("usage_not_accepted")   # ... and only after the Owner accepted how the number will be used
    if f.is_school and f.purpose in PROMOTIONAL | {"payment_reminder"}:
        return Refused("school_rule")   # a school never makes sales calls and never calls about dues or fees
    if f.purpose not in f.allowed_purposes:
        return Refused("purpose_not_allowed")
    local = f.now.astimezone(IST)
    minute = local.hour * 60 + local.minute
    late: Refused | None = None
    if not WINDOW_FROM_MINUTE <= minute < WINDOW_TO_MINUTE:
        late = Refused("outside_window")
    elif local.date().isoformat() in set(f.holidays):
        late = Refused("holiday")
    elif local.isoweekday() not in set(f.hours.days) or not f.hours.from_minute <= minute < f.hours.to_minute:
        late = Refused("outside_hours")
    if late is not None:
        if not hours_bypassed(settings):
            return late
        log.info("telephony_gate hours_bypassed_sandbox rule=%s", late.reason)   # a closed word and the rule that would have refused: never a number
    if f.calls_to_contact_this_week >= f.weekly_limit:
        return Refused("weekly_limit")
    if f.daily_cap is not None and f.calls_today >= f.daily_cap:
        return Refused("daily_cap")
    if f.minutes_cap is not None and f.minutes_today >= f.minutes_cap:
        return Refused("minutes_cap")
    if f.erased_or_archived:
        return Refused("erased_or_archived")
    if f.suppressed:
        return Refused("suppressed")
    if not f.can_contact:
        return Refused("no_consent")
    promotional = is_promotional(f.purpose)
    if f.dnd == "yes":
        return Refused("dnd")   # DND blocks every purpose here; the lawyer may allow transactional calls to a DND number later
    if f.dnd == "unknown" and promotional and f.proof_of_request is not True and f.visit_age_days is None and f.return_call_minutes is None:   # a person who asked to be called is not a cold call: the do-not-disturb scrub is for numbers we reach without a request
        return Refused("dnd_unknown")
    if f.say_ai and not has_ai_disclosure(f.opening_line):   # (owner, 20 Nov 2026: required only when the greeting is set to say it; the honest answer when asked is not a gate, it is in every prompt and in code)
        return Refused("no_ai_disclosure")
    if f.active_calls_to_number > 0:
        return Refused("already_calling")
    if f.active_calls_total >= settings.max_concurrent:
        return Refused("too_many_calls")
    if f.workspace_lines is not None and f.active_calls_workspace >= f.workspace_lines:
        return Refused("too_many_calls")   # every line of the workspace is on a call (the plain reason an outbound call is refused: "all your lines are busy")
    return Allowed(promotional)


@dataclass(frozen=True)
class InboundFacts:
    to_number: str                  # the ExoPhone that was rung
    now: datetime
    line_known: bool = False        # the number belongs to a workspace
    inbound_on: bool = False        # that workspace answers inbound calls
    hours: Hours | None = None      # inside these the assistant talks; outside it only leaves a short message (see InboundDecision)
    blocked_caller: bool = False
    active_calls_total: int = 0
    workspace_lines: int | None = None   # EXTRA_LINES: the lines of the workspace that owns the number; None = the deployment's limit alone
    active_calls_workspace: int = 0
    from_number: str | None = None   # the caller (None: not known; a sandbox then relies on the stream's own check)


@dataclass(frozen=True)
class InboundDecision:
    talk: bool                      # False: play the short after-hours message and offer a callback, no conversation
    reason: str = ""


def check_inbound(settings: Settings, f: InboundFacts) -> InboundDecision | Refused:
    if settings.mode == "off":
        return Refused("telephony_off")
    if settings.mode == "sandbox" and f.from_number is not None and normalise(f.from_number) not in settings.sandbox_numbers:
        return Refused("not_on_sandbox_list")   # a sandbox answers only the numbers on its list
    if settings.mode == "live" and not settings.live_confirmed:
        return Refused("live_not_confirmed")
    if not f.line_known:
        return Refused("no_such_line")
    if not f.inbound_on:
        return Refused("inbound_off")
    if f.blocked_caller:
        return Refused("blocked_caller")
    if f.active_calls_total >= settings.max_concurrent:
        return Refused("too_many_calls")   # the deployment's hard safety limit, above every workspace's own lines
    if f.workspace_lines is not None and f.active_calls_workspace >= f.workspace_lines:
        return Refused("too_many_calls")   # this workspace's lines are all busy: the caller hears the line is busy
    if f.hours is not None:
        local = f.now.astimezone(IST)
        minute = local.hour * 60 + local.minute
        if local.isoweekday() not in set(f.hours.days) or not f.hours.from_minute <= minute < f.hours.to_minute:
            if hours_bypassed(settings):
                log.info("telephony_gate hours_bypassed_sandbox rule=outside_hours")
                return InboundDecision(True)
            return InboundDecision(False, "outside_hours")
    return InboundDecision(True)
