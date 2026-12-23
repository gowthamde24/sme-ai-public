# ruff: noqa: E501
"""What a call list row says about a call, in plain words (13 Nov 2026, for the Calls page): a `status` from a closed list and an `outcome_sentence` made ONLY from closed words (state, end reason, the result category, the refusal reason): no customer
text, no number, no name, nothing the model wrote. English drafts; the web may reword."""

from __future__ import annotations

from typing import Any, Literal

# "transferred" is kept only so an older screen's filter is still accepted: no call gets it, because nothing hands a call to a person today (take-over is off and writes nothing on the call's row)
Status = Literal["completed", "cut_short", "asked_person", "transferred", "no_answer", "rejected", "spam", "live"]
CUT_SHORT_S = 10   # an answered call this short, with no word from the caller and no result, did not "complete"
QUICK_HANGUP_S = 5   # an answered call over in under this many seconds: "Hung up at once" (audit 22 Dec, item 18); nothing real can be said in it, whatever result the row carries
QUICK_HANGUP_SENTENCE = "Hung up at once"

CATEGORY_SENTENCE = {
    "interested": "Interested; wants to know more",
    "visit_booked": "Visit booked",
    "order_likely": "Likely to order",
    "not_interested": "Not interested",
    "wrong_number": "Wrong number",
    "too_costly": "Found it too costly",
    "call_back_later": "Asked for a call back later",
    "already_bought": "Already bought elsewhere",
    "do_not_call": "Asked us not to call again",
}
OUTCOME_SENTENCE = {"positive": "The call went well", "negative": "Not interested", "unclear": "No clear result", "no_answer": "No answer", "failed": "The call did not connect"}
STATE_SENTENCE = {"no_answer": "No answer", "busy": "The line was busy", "voicemail": "Went to voicemail", "failed": "The call did not connect", "cancelled": "Cancelled before it was placed", "queued": "Waiting to be placed", "ringing": "Ringing"}
REFUSED_SENTENCE = {
    "blocked_caller": "Blocked caller",
    "outside_window": "Not called: outside calling hours", "outside_hours": "Not called: outside calling hours", "holiday": "Not called: a holiday",
    "no_consent": "Not called: no consent", "no_proof_of_request": "Not called: this person has not asked us to call", "prospect_no_ai_call": "Not called: Lead Finder prospects are never called by the assistant", "suppressed": "Not called: asked us to stop", "dnd": "Not called: on the do-not-disturb list", "dnd_unknown": "Not called: do-not-disturb could not be checked",
    "workspace_paused": "Not called: the assistant is paused", "complaints_pause": "Not called: calls are paused after people asked us to stop", "billing_blocked": "Not called: balance too low",
    "enquiry_too_old": "Not called: the person's enquiry is too old to call about (seven days; an application, three months) and no registered consent is recorded",
    "outbound_not_real": "Not called: real outgoing calls are not switched on yet", "no_own_number": "Not called: the business needs its own verified number first",
    "usage_not_accepted": "Not called: the owner has not yet accepted how the number will be used",
    "outbound_paused_by_staff": "Not called: outgoing calls are paused for now",
    "daily_cap": "Not called: this workspace has reached its limit of calls for today",
}


def status_of(row: dict[str, Any], live: bool) -> Status:
    state = str(row.get("state") or "")
    if live:
        return "live"
    if state == "refused":
        return "spam" if row.get("refuse_reason") == "blocked_caller" else "rejected"
    if state == "cancelled":
        return "rejected"
    if state in ("no_answer", "busy", "voicemail", "failed", "queued", "ringing"):
        return "no_answer"
    if row.get("end_reason") == "handover":
        return "asked_person"
    return "cut_short" if cut_short(row) else "completed"


def cut_short(row: dict[str, Any]) -> bool:
    """Answered, over within seconds, nothing from the caller written down and no result: "Ended early" (1 Dec 2026: calls cut a second after the answer read as Completed). It does not say who hung up.
    `caller_spoke` comes from the database (it knows without the list carrying the words); without it nothing is ever called cut short. Mirrors app.phone_call_status."""
    seconds = row.get("duration_s")
    return (row.get("state") == "completed" and bool(row.get("answered_at")) and not row.get("category") and row.get("caller_spoke") is False
            and isinstance(seconds, int) and not isinstance(seconds, bool) and seconds < CUT_SHORT_S)


# a short call whose result a person must still act on keeps its own words: "Do not call", "Wrong number", "Call back later" win over "Hung up at once" (review of #1709)
QUICK_HANGUP_YIELDS_TO = frozenset({"do_not_call", "wrong_number", "call_back_later"})


def quick_hangup(row: dict[str, Any]) -> bool:
    """Answered and over in under five seconds (audit 22 Dec, item 18: 2-second calls read "Spoke", "Visit booked"). A label only: `status_of` is unchanged, so it still matches app.phone_call_status and every count.
    Never for a call whose category is one of QUICK_HANGUP_YIELDS_TO (a short call that put someone on do-not-call says so)."""
    seconds = row.get("duration_s")
    return (row.get("state") == "completed" and bool(row.get("answered_at")) and row.get("end_reason") != "handover" and row.get("category") not in QUICK_HANGUP_YIELDS_TO
            and isinstance(seconds, int) and not isinstance(seconds, bool) and 0 <= seconds < QUICK_HANGUP_S)


def _asked(row: dict[str, Any]) -> str:
    """The caller asked for a person: nobody was put through. `handled_at` = the team marked the call as dealt with."""
    return "asked_person_done" if row.get("handled_at") else "asked_person"


ASKED_SENTENCE = {"asked_person": "Asked for a person: call them back", "asked_person_done": "Asked for a person: called back"}
# 22 Dec 2026: the summary's "visit_booked" only says the caller wanted a visit; "Visit booked" is said only when the call HAS a visit (`visit_linked`, from the database), else "Visit asked for"
VISIT_ASKED_CODE = "visit_asked"
VISIT_ASKED_SENTENCE = "Visit asked for"


def _visit_unbooked(row: dict[str, Any]) -> bool:
    return row.get("category") == "visit_booked" and row.get("visit_linked") is not True


def code_of(row: dict[str, Any], live: bool) -> str:
    """The closed word the sentence is made from, so a screen can word it in the person's own language (26 Nov 2026): `live`, `refused_<reason>` (or `refused`), `state_<state>`, `asked_person`, `asked_person_done`,
    `quick_hangup`, `cut_short`, `visit_asked` (the caller wanted a visit and the call has none yet), `category_<category>`, `outcome_<outcome>` or `finished`. Always one of them, never empty; `outcome_sentence` stays as the English fallback and says exactly what the English of this code is."""
    state = str(row.get("state") or "")
    if live:
        return "live"
    if state == "refused":
        reason = str(row.get("refuse_reason"))
        return f"refused_{reason}" if reason in REFUSED_SENTENCE else "refused"
    if state in STATE_SENTENCE:
        return f"state_{state}"
    if row.get("end_reason") == "handover":
        return _asked(row)
    if quick_hangup(row):
        return "quick_hangup"
    if cut_short(row):
        return "cut_short"
    if _visit_unbooked(row):
        return VISIT_ASKED_CODE
    category = row.get("category")
    if isinstance(category, str) and category in CATEGORY_SENTENCE:
        return f"category_{category}"
    outcome = row.get("outcome")
    if str(outcome) in OUTCOME_SENTENCE:
        return f"outcome_{outcome}"
    return "finished"


def all_codes() -> list[str]:
    """Every code `code_of` can give (the web words each one; a test keeps this list and the sentences equal)."""
    return sorted(["live", "refused", "quick_hangup", "cut_short", *ASKED_SENTENCE, "finished", VISIT_ASKED_CODE, *(f"refused_{k}" for k in REFUSED_SENTENCE), *(f"state_{k}" for k in STATE_SENTENCE), *(f"category_{k}" for k in CATEGORY_SENTENCE), *(f"outcome_{k}" for k in OUTCOME_SENTENCE)])


def sentence_of(row: dict[str, Any], live: bool) -> str:
    state = str(row.get("state") or "")
    if live:
        return "Talking now"
    if state == "refused":
        return REFUSED_SENTENCE.get(str(row.get("refuse_reason")), "The call was not placed")
    if state in STATE_SENTENCE:
        return STATE_SENTENCE[state]
    if row.get("end_reason") == "handover":
        return ASKED_SENTENCE[_asked(row)]
    if quick_hangup(row):
        return QUICK_HANGUP_SENTENCE
    if cut_short(row):
        return "Ended early"
    if _visit_unbooked(row):
        return VISIT_ASKED_SENTENCE
    category = row.get("category")
    if isinstance(category, str) and category in CATEGORY_SENTENCE:
        return CATEGORY_SENTENCE[category]
    outcome = row.get("outcome")
    return OUTCOME_SENTENCE.get(str(outcome), "Call finished")
