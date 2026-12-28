"""The Calls page, from the database's shape to the API's (job phone-calls part 6): the contact's display name (never an internal id), live calls with their seconds so far, a short summary line for the list, and the
transcript only where the database handed it over (Owner and Admin)."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from app.connectors.phone import normalise
from app.display_name import NO_NAME, person_title, real_name
from app.errors import ApiError
from app.telephony import call_words, caller_guard, hand_over
from app.telephony.models import (
    AnswerLabelledOut,
    BookVisitFromCallIn,
    CallBackOut,
    CallDetailOut,
    CallerMemoryOut,
    CallOut,
    CallsOut,
    CorrectionIn,
    CorrectionOut,
    HandOverIn,
    HandOverOut,
    RefusalAnswerOut,
    RefusalCheckOut,
    ReturnCallOut,
    TakeOverSettingOut,
    VisitAskedOut,
)
from app.telephony.persona import DEFAULT_ASSISTANT
from app.telephony.repository import NotPossibleError, OwnLineError

LIVE = ("queued", "ringing", "in_progress")
LIVE_MAX_S = 600   # a call is never shown as live for longer than 10 minutes (owner, 9 Nov 2026)
POLL_AFTER_S = 5
SHORT = 140


def _short(text: Any) -> str | None:
    if not isinstance(text, str) or not text.strip():
        return None
    one = " ".join(text.split())
    return one if len(one) <= SHORT else one[: SHORT - 1].rstrip() + "…"


def _parse(value: Any) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else None


def _given(row: dict[str, Any]) -> str | None:
    """The name this call itself knows: what a person typed in its place (`corrected_name`, 27 Dec 2026), else the one that was heard."""
    raw = row.get("captured")
    return next((n.strip() for n in (row.get("corrected_name"), raw.get("name") if isinstance(raw, dict) else None) if isinstance(n, str) and n.strip()), None)


def _name(row: dict[str, Any]) -> str | None:
    """A real name only: the contact's, else the one the caller gave on the call."""
    return real_name(row.get("contact_name")) or _given(row)


def _who(row: dict[str, Any]) -> str:
    """The contact's name or phone; else the name the caller gave on the call; else "Customer ending 998"; else "New enquiry" (an older call)."""
    raw = row.get("captured")
    captured: dict[str, Any] = raw if isinstance(raw, dict) else {}
    title = person_title(row.get("contact_name"), phone=row.get("contact_phone")) or NO_NAME
    if row.get("contact_name") or row.get("contact_phone"):
        return person_title(row.get("contact_name"), _given(row), phone=row.get("contact_phone")) or title
    if row.get("direction") == "outbound" and not row.get("lead_id") and not row.get("task_id"):
        return "Test call"   # the only outbound call with nobody behind it is the Owner's test call
    name = _given(row)
    if captured.get("caller_number") == caller_guard.HIDDEN and name is None:
        return caller_guard.LABEL
    return name or person_title(phone=captured.get("caller_ending")) or title


def _captured(row: dict[str, Any]) -> dict[str, Any]:
    raw = row.get("captured")
    return raw if isinstance(raw, dict) else {}


def _words(value: Any) -> str | None:
    return " ".join(value.split())[:120] if isinstance(value, str) and value.strip() else None


def _clear_at(captured: dict[str, Any]) -> datetime | None:
    """ONLY a clear time the caller agreed to (captured.visit_at, a full date and time with its offset, checked by code against the slots offered): never a guess from their words."""
    raw = captured.get("visit_at")
    if not isinstance(raw, str):
        return None
    try:
        at = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo is not None else None


def asked_for_visit(row: dict[str, Any]) -> bool:
    """The call asked for a visit: a clear time, a day or a time in the caller's words, or the summary's "visit_booked"."""
    captured = _captured(row)
    return _clear_at(captured) is not None or bool(_words(captured.get("visit_day")) or _words(captured.get("visit_time"))) or row.get("category") == "visit_booked"


def linked(state: dict[str, Any] | None) -> bool:
    """The call has its visit, and it is not cancelled (a cancelled visit is never "Visit booked")."""
    return bool(state and state.get("visit_id") and state.get("visit_status") != "cancelled")


def visit_asked(row: dict[str, Any], state: dict[str, Any] | None) -> VisitAskedOut | None:
    """What the Calls screens show about the visit the caller asked for (22 Dec 2026). `state` is the database's word on the call (call_visit_state_for), None when it could not be asked: then nothing is offered."""
    if not asked_for_visit(row):
        return None
    captured = _captured(row)
    reason: str | None = None
    if row.get("sandbox") or row.get("simulated"):
        reason = "test_call"
    elif state is not None and state.get("visit_id"):
        reason = "visit_cancelled" if state.get("visit_status") == "cancelled" else "already_booked"
    elif row.get("direction") != "inbound":
        reason = "no_number"   # only an incoming call's number is ever kept
    elif state is not None and not state.get("has_number"):
        reason = "no_number"
    elif state is not None and (state.get("on_do_not_call") or row.get("category") == "do_not_call"):
        reason = "do_not_call"
    bookable = reason is None and state is not None and row.get("state") not in LIVE
    return VisitAskedOut(at=_clear_at(captured), day_text=_words(captured.get("visit_day")), time_text=_words(captured.get("visit_time")), bookable=bookable, reason=reason)  # type: ignore[arg-type]


def shape(row: dict[str, Any], now: datetime) -> dict[str, Any]:
    created = _parse(row["created_at"])
    assert created is not None   # noqa: S101 - the column is not null
    # the one definition of "live" is the database's (app.phone_call_is_live: fresh, under 10 minutes old, a heartbeat within 6 minutes); this is the same rule again, so a screen is never told
    # a stale call is live, whichever repository answered
    live = bool(row["state"] in LIVE and row.get("live", True) and (now - created).total_seconds() <= LIVE_MAX_S)
    duration = row.get("duration_s")
    answered = _parse(row.get("answered_at"))
    return {
        "id": str(row["id"]), "direction": row["direction"], "state": row["state"], "live": live, "who": _who(row), "name": _name(row),
        "assistant_name": row.get("assistant_name") or DEFAULT_ASSISTANT, "line": row.get("line"), "line_ending": row.get("line_ending"),
        "purpose": row.get("purpose"), "language": row.get("language"), "created_at": created, "answered_at": _parse(row.get("answered_at")), "ended_at": _parse(row.get("ended_at")),
        "elapsed_s": (max(0, int((now - answered).total_seconds())) if answered is not None else 0) if live else duration, "duration_s": duration,
        "outcome": row.get("outcome"), "category": row.get("category"), "summary_short": _short(row.get("summary")), "refuse_reason": row.get("refuse_reason"),
        "lead_id": str(row["lead_id"]) if row.get("lead_id") else None, "task_id": str(row["task_id"]) if row.get("task_id") else None,
        "sandbox": bool(row.get("sandbox")), "simulated": bool(row.get("simulated")), "ai_disclosed": bool(row.get("ai_disclosed")), "recorded": False, "cost_paise": int(row.get("cost_paise") or 0),
        "callback_at": _parse(row.get("callback_at")),
        "qualification": row.get("qualification") if row.get("qualification") in ("qualified", "rejected", "unclear") else None,
        "status": call_words.status_of(row, live), "outcome_sentence": call_words.sentence_of(row, live), "outcome_code": call_words.code_of(row, live),
        # labels only (audit 22 Dec, items 17 + 18): no count changes. `test_call` = a sandbox or simulated call (as `from_test_call` and the list's "test" bucket); `quick_hangup` = answered and over in under 5 seconds
        "test_call": bool(row.get("sandbox") or row.get("simulated")), "quick_hangup": (not live) and call_words.quick_hangup(row),
    }


def _refusal_keys(state: dict[str, Any], keys_of: Callable[[str], dict[str, Any] | None]) -> list[dict[str, Any]]:
    """The keyed scrambles of the numbers a question is about (the database names them to an Owner or Admin only)."""
    return [{"number": n, **keys} for n in state.get("numbers") or [] if (phone := normalise(n)) and (keys := keys_of(phone)) is not None]


class CallsService:
    def __init__(self, repo: Any, clock: Any = lambda: datetime.now(UTC), *, announce_takeover: bool = False, takeover_allowed: bool = False, search_enabled: bool = False, hand_over_on: bool = False, return_calls_on: bool = False, caller_memory_on: bool = False) -> None:
        self.caller_memory_on = caller_memory_on   # CALLER_MEMORY (off): the assistant can know a returning caller
        self.return_calls_on = return_calls_on   # HUNG_UP_AUTO_CALL (off): the assistant itself may call back, once, a person who hung up
        self.hand_over_on = hand_over_on   # CALL_HAND_OVER (off): a caller who asks for a person can be connected to the owner's phone
        self._repo, self._clock = repo, clock
        self.search_enabled = search_enabled   # CALL_SEARCH (off): the search of the words said on calls; 404 while off
        self.takeover_allowed = takeover_allowed   # TAKEOVER_ALLOWED (off): listening in on a live call is not available at launch; a business's own switch cannot turn it on
        self.announce_takeover = announce_takeover   # TAKEOVER_ANNOUNCE: a short spoken announcement to the caller when a person takes over (off by default; owner decision pending)

    # ---- the live take-over switch (job TO) ----------------------------------------------------------------------------------------------------
    def takeover_setting(self, token: str, tenant_id: uuid.UUID) -> TakeOverSettingOut:
        got = self._repo.takeover_get(token, tenant_id)
        return TakeOverSettingOut(enabled=bool(got.get("enabled")) and self.takeover_allowed, updated_at=_parse(got.get("updated_at")), announces=self.announce_takeover)

    def set_takeover(self, token: str, tenant_id: uuid.UUID, enabled: bool) -> TakeOverSettingOut:
        if enabled and not self.takeover_allowed:
            raise ApiError(409, "takeover_unavailable", "Listening in on a live call is not available yet.")   # off is always allowed; on is not, whatever the saved switch says
        got = self._repo.takeover_set(token, tenant_id, enabled)
        return TakeOverSettingOut(enabled=bool(got.get("enabled")), updated_at=_parse(got.get("updated_at")), announces=self.announce_takeover)

    def takeover_enabled(self, token: str, tenant_id: uuid.UUID) -> bool:
        """Is take-over switched on for this business? Fails CLOSED: if the setting cannot be read, the answer is no."""
        if not self.takeover_allowed:
            return False   # not available at launch (owner, 18 Nov 2026): a switch saved earlier counts for nothing
        try:
            return bool(self._repo.takeover_get(token, tenant_id).get("enabled"))
        except Exception as exc:  # noqa: BLE001 - only the class is logged
            logging.getLogger("app.telephony.service").warning("takeover_setting_unreadable %s", exc.__class__.__name__)
            return False

    def search(self, token: str, tenant_id: uuid.UUID, body: Any) -> dict[str, Any]:
        out: dict[str, Any] = self._repo.search(token, tenant_id, body.q, body.who, body.direction, body.limit, body.offset)
        return out

    def text_retention(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        raw = self._repo.text_retention_get(token, tenant_id)
        return {"days": raw.get("days"), "updated_at": raw.get("updated_at")}

    def set_text_retention(self, token: str, tenant_id: uuid.UUID, days: int | None) -> dict[str, Any]:
        raw = self._repo.text_retention_set(token, tenant_id, days)
        return {"days": raw.get("days"), "updated_at": raw.get("updated_at")}

    def hand_over(self, token: str, tenant_id: uuid.UUID) -> HandOverOut:
        """While the deployment cannot connect calls, nothing is read: every shop calls back."""
        return HandOverOut(available=True, **self._repo.hand_over_get(token, tenant_id)) if self.hand_over_on else HandOverOut()

    def set_hand_over(self, token: str, tenant_id: uuid.UUID, body: HandOverIn) -> HandOverOut:
        if not self.hand_over_on:
            raise ApiError(409, "hand_over_unavailable", "Connecting a caller to your phone is not available yet.")
        phone = normalise(body.phone) if body.phone and body.phone.strip() else None
        if (phone is None and (body.enabled or (body.phone or "").strip())) or (phone is not None and not hand_over.INDIAN_MOBILE.fullmatch(phone)):
            raise ApiError(422, "not_a_mobile", "Give an Indian mobile number with ten digits.")
        if body.from_minute >= body.to_minute:
            raise ApiError(422, "hours_wrong", "The end must be after the start.")
        try:
            got = self._repo.hand_over_set(token, tenant_id, body.enabled, phone, sorted(set(body.days)), body.from_minute, body.to_minute)
        except OwnLineError:
            raise ApiError(409, "own_line", "This number is answered by your assistant. Give your own mobile number.") from None
        except NotPossibleError:   # a line of another shop: refused, and not said why
            raise ApiError(409, "number_not_possible", "Callers cannot be connected to this number. Give your own mobile number.") from None
        return HandOverOut(available=True, **got)

    def return_call(self, token: str, tenant_id: uuid.UUID) -> ReturnCallOut:
        """While the deployment cannot do it, nothing is read: the assistant calls nobody back."""
        return ReturnCallOut(available=True, **self._repo.return_call_get(token, tenant_id)) if self.return_calls_on else ReturnCallOut()

    def set_return_call(self, token: str, tenant_id: uuid.UUID, enabled: bool) -> ReturnCallOut:
        if not self.return_calls_on:
            raise ApiError(409, "return_call_unavailable", "Your assistant cannot call people back by itself yet.")
        return ReturnCallOut(available=True, **self._repo.return_call_set(token, tenant_id, enabled))

    def caller_memory(self, token: str, tenant_id: uuid.UUID) -> CallerMemoryOut:
        return CallerMemoryOut(available=True, **self._repo.caller_memory_get(token, tenant_id)) if self.caller_memory_on else CallerMemoryOut()

    def set_caller_memory(self, token: str, tenant_id: uuid.UUID, enabled: bool) -> CallerMemoryOut:
        if not self.caller_memory_on:
            raise ApiError(409, "caller_memory_unavailable", "Your assistant cannot remember callers yet.")
        return CallerMemoryOut(available=True, **self._repo.caller_memory_set(token, tenant_id, enabled))

    def takeover_event(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, event: str, **detail: int) -> None:
        """One audit entry for a take-over session event (start, whisper, hang_up, end). Numbers only: never a word that was said."""
        self._repo.takeover_event(token, tenant_id, call_id, event, {k: int(v) for k, v in detail.items()})

    def counts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        doc = self._repo.counts(token, tenant_id)
        return {"buckets": {k: int(v) for k, v in dict(doc.get("buckets") or {}).items()}, "statuses": {k: int(v) for k, v in dict(doc.get("statuses") or {}).items()}}

    def list(self, token: str, tenant_id: uuid.UUID, state: str, limit: int, before: datetime | None, bucket: str = "all", status: str | None = None) -> CallsOut:
        rows = self._repo.list_calls(token, tenant_id, state, limit + 1, before, bucket, status)
        page, more = self._with_corrected_names(token, tenant_id, rows[:limit]), len(rows) > limit
        now = self._clock()
        states = self.visit_states(token, tenant_id, page)
        items = [self._with_visit(r, states, now) for r in page]
        cursor = page[-1]["created_at"] if more and page else None
        return CallsOut(items=items, next_cursor=cursor, updated_at=now, poll_after_s=POLL_AFTER_S)

    def _with_corrected_names(self, token: str, tenant_id: uuid.UUID, rows: Sequence[dict[str, Any]]) -> Sequence[dict[str, Any]]:
        """The calls of people who are not saved, with the name a person typed for them. A call with a saved name needs none; when the names cannot be read the calls stay as they were heard."""
        nameless = [uuid.UUID(str(r["id"])) for r in rows if real_name(r.get("contact_name")) is None]
        read = getattr(self._repo, "corrected_names", None)
        if read is None or not nameless:
            return rows
        try:
            names = read(token, tenant_id, nameless)
        except Exception as exc:  # noqa: BLE001 - never a failed screen because of a name
            logging.getLogger("app.telephony.service").info("corrected names could not be read (%s)", exc.__class__.__name__)
            return rows
        return [{**r, "corrected_name": names[str(r["id"])]} if str(r["id"]) in names else r for r in rows]

    def correct(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, body: CorrectionIn) -> CorrectionOut:
        return CorrectionOut.model_validate(self._repo.correct(token, tenant_id, call_id, body.summary, body.captured, body.note))

    def handled(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID) -> dict[str, Any]:
        out = self._repo.handled(token, tenant_id, call_id)
        return {"call_id": str(out["call_id"]), "handled_at": out["handled_at"]}

    def refusal_check(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, *, can_answer: bool, keys_of: Callable[[str], dict[str, Any] | None]) -> RefusalCheckOut | None:
        """None: no such question, or the database could not be asked (the call's page is then as before; Today still has the item)."""
        try:
            got = self._repo.refusal_state(token, tenant_id, call_id)
            if isinstance(got, dict) and (keys := _refusal_keys(got, keys_of)):   # (only an Owner or Admin is given numbers) asked again: is a number on the list by itself?
                got = self._repo.refusal_state(token, tenant_id, call_id, keys)
        except Exception as exc:  # noqa: BLE001 - never a failed page because of this; only the class is logged
            logging.getLogger("app.telephony.service").warning("refusal_state_unreadable %s", exc.__class__.__name__)
            return None
        return RefusalCheckOut(**{**got, "can_answer": can_answer}) if isinstance(got, dict) else None

    def answer_refusal(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, answer: str, keys_of: Callable[[str], dict[str, Any] | None]) -> RefusalAnswerOut:
        """`keys_of`: a number's keyed scrambles ({"keys", "also"}) for the do-not-call list. The numbers are those the database names for this question (the kept one, and the ones of the saved people it is about)."""
        made = _refusal_keys(self._repo.refusal_state(token, tenant_id, call_id) or {}, keys_of)
        return RefusalAnswerOut.model_validate(self._repo.refusal_answer(token, tenant_id, call_id, answer, made or None))

    def demo_start(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        out = self._repo.demo_start(token, tenant_id)
        return {"call_id": str(out["call_id"]), "started": bool(out.get("started"))}

    def demo_end(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return {"ended": int(self._repo.demo_end(token, tenant_id).get("ended") or 0)}

    def visit_states(self, token: str, tenant_id: uuid.UUID, rows: Sequence[dict[str, Any]]) -> dict[str, dict[str, Any]] | None:
        """The database's word on the calls that asked for a visit, by call id: their visit (if any) and whether a number is kept. None when it could not be asked (a screen then offers no press and says
        "Visit asked for", never "Visit booked")."""
        ids: list[uuid.UUID] = []
        for r in rows:
            if asked_for_visit(r):
                try:
                    ids.append(uuid.UUID(str(r["id"])))
                except (KeyError, ValueError):
                    continue
        if not ids:
            return {}
        fetch = getattr(self._repo, "call_visit_states", None)
        if fetch is None:
            return None
        try:
            got = fetch(token, tenant_id, ids[:100])
        except Exception as exc:  # noqa: BLE001 - never a failed screen because of this; only the class is logged
            logging.getLogger("app.telephony.service").warning("call_visit_states_unreadable %s", exc.__class__.__name__)
            return None
        return {str(g.get("call_id")): g for g in got if isinstance(g, dict)}

    @staticmethod
    def _with_visit(row: dict[str, Any], states: dict[str, dict[str, Any]] | None, now: datetime) -> CallOut:
        st = states.get(str(row.get("id"))) if states is not None else None
        if states is not None and (st is not None or not asked_for_visit(row)):
            row = {**row, "visit_linked": linked(st)}
        out = CallOut(**shape(row, now))
        out.visit_asked = visit_asked(row, st)
        return out

    def book_visit(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, body: BookVisitFromCallIn, keys: dict[str, Any] | None, also: dict[str, Any] | None = None) -> dict[str, Any]:
        """"Book this visit" (migration 20261231998690): the database finds or makes the contact and the lead from the number it keeps, and books the visit; nothing is sent."""
        more = {} if body.send_confirmation is None else {"send": body.send_confirmation}
        out: dict[str, Any] = self._repo.book_visit(token, tenant_id, call_id, body.date.isoformat(), body.slot_start, body.name, keys, also, **more)
        return out

    def test_call_ids(self, token: str, tenant_id: uuid.UUID, call_ids: Sequence[uuid.UUID]) -> set[uuid.UUID]:
        """Which of these calls were test calls (sandbox or simulated: the calls list's own 'test' bucket, newest 100). Empty when none is or the list cannot be read: a screen without the mark is the screen as before."""
        if not call_ids:
            return set()
        try:
            rows = self._repo.list_calls(token, tenant_id, "all", 100, None, "test", None)
        except Exception:  # noqa: BLE001 - never a failed screen because of a mark
            return set()
        wanted = {str(i) for i in call_ids}
        return {uuid.UUID(str(r["id"])) for r in rows if isinstance(r, dict) and str(r.get("id")) in wanted}

    def names(self, token: str, tenant_id: uuid.UUID, call_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, str]:
        """What the Calls page calls the person of each of these calls (the newest 100 calls), when anything is known about them. Empty when the list cannot be read."""
        if not call_ids:
            return {}
        try:
            rows = self._repo.list_calls(token, tenant_id, "all", 100, None, "all", None)
        except Exception:  # noqa: BLE001 - never a failed screen because of a name
            return {}
        wanted = {str(i) for i in call_ids}
        mine = self._with_corrected_names(token, tenant_id, [r for r in rows if isinstance(r, dict) and str(r.get("id")) in wanted])
        return {uuid.UUID(str(r["id"])): who for r in mine if (who := _who(r)) not in (NO_NAME, "Test call")}

    def same_callers(self, token: str, tenant_id: uuid.UUID, call_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, str]:
        """A label per call: two calls from one number carry the same one ("caller 1"). For telling people apart without handing the number to whoever counts them; a call without a kept number is not in it."""
        labels: dict[str, str] = {}
        return {call: labels.setdefault(kept.phone, f"caller {len(labels) + 1}") for call, kept in self.call_back_numbers(token, tenant_id, call_ids).items()}

    def call_back_numbers(self, token: str, tenant_id: uuid.UUID, call_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, CallBackOut]:
        """The numbers kept for these calls, by call id. Empty when there is none, the role may not read them, or the database cannot be asked: a screen without the number is the screen as before."""
        fetch = getattr(self._repo, "call_back_numbers_for", None)
        if fetch is None or not call_ids:
            return {}
        try:
            rows = fetch(token, tenant_id, call_ids)
        except Exception:  # noqa: BLE001 - never a failed screen because of this
            return {}
        out: dict[uuid.UUID, CallBackOut] = {}
        for row in rows:
            try:
                out[uuid.UUID(str(row["call_id"]))] = CallBackOut(phone=str(row["phone"]), on_do_not_call=bool(row.get("on_do_not_call")), expires_at=row["expires_at"], why=row.get("why"))
            except (KeyError, ValueError):
                continue
        return out

    def get(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID) -> CallDetailOut:
        row = self._repo.get(token, tenant_id, call_id)
        states = self.visit_states(token, tenant_id, [row])
        st = states.get(str(row.get("id"))) if states is not None else None
        if states is not None and (st is not None or not asked_for_visit(row)):
            row = {**row, "visit_linked": linked(st)}
        fixed = row.get("correction")
        typed = fixed.get("captured") if isinstance(fixed, dict) else None
        if isinstance(typed, dict):
            row = {**row, "corrected_name": typed.get("name")}
        base = shape(row, self._clock())
        base["visit_asked"] = visit_asked(row, st)
        transcript = row.get("transcript")
        captured = row.get("captured")
        answers = row.get("answers")
        snapshot = row.get("answers_labelled")
        return CallDetailOut(**base, contact_id=str(row["contact_id"]) if row.get("contact_id") else None, summary=row.get("summary"), end_reason=row.get("end_reason"), correction=CorrectionOut.model_validate(fixed) if isinstance(fixed, dict) else None,
                             captured={str(k): str(v) for k, v in captured.items() if k != "caller_ending"} if isinstance(captured, dict) else None,
                             answers={str(k): v for k, v in answers.items() if isinstance(v, str | int | float | bool)} if isinstance(answers, dict) else None,
                             answers_labelled=[AnswerLabelledOut.model_validate(a) for a in snapshot if isinstance(a, dict)] if isinstance(snapshot, list) else None,
                             transcript=[t for t in transcript if isinstance(t, dict)] if isinstance(transcript, list) else None)  # type: ignore[misc]
