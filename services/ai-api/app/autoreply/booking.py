"""Booking a visit by WhatsApp (appointment booking, 14 Nov 2026). Before the model drafts a reply, a customer's message that is about a booking is answered by CODE:

  "book" / "appointment" / "visit" ...  -> the next free times, numbered ("Reply with the number")
  "1", "2", "3" (only a number)         -> that time from the LAST offer is booked (the database holds the offer: nothing is guessed from words)
  RESCHEDULE / "change the time"        -> new free times for the visit our last visit message was about; the number moves it
  CANCEL / "visit వద్దు"                 -> that visit is cancelled, once per message, and only when the WHOLE message is a clear cancel (visit_intent.py)
  "do not cancel", "cancel my order" ... -> nothing is cancelled: which visit they have and the two words, and an open item for the team
  two visits and not clear which        -> a numbered list; the number names the visit
  "వద్దు" alone, right after our visit message -> which visit it is and how to cancel it: nothing is cancelled on a bare no

A business that saved no opening hours has no times to offer: the team gets ONE open item with a fixed text ("Visit request: read the chat ...") and the reply says so. No date is read, asked or
promised here. RESCHEDULE and CANCEL always go to the team there: they add or change that item to "Visit request changed: read the chat". When it cannot be written down, nothing is promised.

The database decides everything (hours, closed days, buffer, staff, capacity, Google busy time, one person cannot be in two places, the owner's switch "the assistant may book visits"): this module only reads
the customer's words, asks, and says the fixed templates (app.visits.booking_texts). When the business has not switched it on, or a message is not about booking, it returns None and the usual reply goes on.
Counts, never words or numbers, are logged. Languages: by the script of the message (Telugu, Hindi, Kannada) else English; words nobody approved (booking_texts.is_approved) are held for a person."""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Literal, Protocol

from app.assistant.language import detect_owner_language
from app.autoreply import visit_intent
from app.tenancy.repository import RepositoryError, TokenRejected
from app.visits import booking_texts as bt
from app.visits import confirm_texts, texts
from app.visits.confirm_send import send_args

logger = logging.getLogger("app.autoreply.booking")

_CHOICE = re.compile(r"^\s*([1-9])\s*[.)]?\s*$")
_NO = r"(?:వద్దు(?:\s*అండి|ండి)?|vaddu(?:\s*andi)?|oddu|नहीं\s*चाहिए|नहीं|nahi(?:n)?\s*chahiye|nahi(?:n)?|ಬೇಡ(?:\s*ರಿ)?|beda|no(?:\s*,?\s*thanks?(?:\s*you)?)?)"
# the WHOLE message is "no": it says what about only as an answer to our own visit message, and even then the visit is not cancelled on it (_answered_no)
_ONLY_NO = re.compile(rf"^\s*{_NO}\s*[.!]*\s*$", re.IGNORECASE)
_ONE_WORD = re.compile(r"^\s*(?:[1-9]\s*[.)]?|cancel|reschedule)\s*[.!]*\s*$", re.IGNORECASE)   # says nothing about the language it is written in
# "I can't visit / can't come" asks for no visit (unless the same message asks to book one)
_CANNOT = re.compile(r"(\b(can'?t|can’t|cannot|can not|unable to|won'?t be able to|won’t be able to)\s+(visit|come|make it)\b|రాలే[నమ]|नहीं आ (सक|पा)|ಬರಲು ಆಗ(ುವುದಿಲ್ಲ|ುತ್ತಿಲ್ಲ|ಲ್ಲ|ಲ್ವ))", re.IGNORECASE)
_BOOK_ONE = re.compile(r"(\b(book|slots?|can i (visit|come)|another (appointment|day|time))\b|బుక్ చే|बुक कर|बुकिंग कर|ಬುಕ್ ಮಾಡ)", re.IGNORECASE)
_BOOK = re.compile(r"(\bbook(ing)?\b|\bappointments?\b|\bslots?\b|\bvisit\b|\bwhen can i (come|visit)\b|అపాయింట్|బుక్|బుకింగ్|अपॉइंटमेंट|बुक|बुकिंग|ಅಪಾಯಿಂಟ್|ಬುಕ್|ಬುಕಿಂಗ್)", re.IGNORECASE)


class BookingRepository(Protocol):
    def offer_slots(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, language: str, visit: uuid.UUID | None) -> dict[str, Any]: ...
    def book_choice(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, choice: int, visit_id: uuid.UUID) -> dict[str, Any]: ...
    def visit_wish(self, token: str, enquiry: uuid.UUID, wish: str, choice: int | None = None) -> dict[str, Any]: ...
    def next_visit(self, token: str, tenant: uuid.UUID, lead: uuid.UUID) -> dict[str, Any]: ...
    def note(self, token: str, enquiry_id: uuid.UUID, promise: bool, kind: str | None, item: str | None, needed_by: str | None, product: str | None) -> dict[str, Any]: ...


class NotNow(Exception):
    """Nothing was done and nothing is answered: the customer has written again since (that message counts), or a cancel is only seconds old. The message is left as it is and is looked at again."""


@dataclass(frozen=True)
class BookingReply:
    text: str
    language: str
    gloss_en: str | None
    hold: bool   # words nobody approved wait for a person
    confirmed: bool = False   # the confirmation message went as the answer: this text is not sent
    late: bool = False   # hours late, or the visit is over: nothing is sent, the team has the item


# The two lines on the team's list: fixed words, never the customer's (owner, 16 Nov 2026). public.scheduler_auto_reply_note and public.appointment_next_for_customer know them by their start
# (migration 20261231998799), and the web shows them in the reader's language (components/v2/app/today/visit-request.ts).
REQUEST = "Visit request: read the chat and confirm the day and time"
REQUEST_CHANGED = "Visit request changed: read the chat"
LATE_NOTE = "too late for an automatic answer: the team was told"   # the same, for a message that was read hours late
CONFIRMED = "the visit confirmation is the answer"   # the note on the customer's message
Wish = Literal["cancel", "move"]
# why the time a number named cannot be had (migration 20261231998859), and how the fresh times are introduced: "just taken" only when it was
_AGAIN: dict[str, bt.Kind] = {"taken": "taken", "too_near": "too_near", "not_open": "offer"}
_WISHES: dict[Wish, str] = {"cancel": "Wants to cancel", "move": "Wants another time"}


def changed_line(wish: Wish, starts_at: datetime) -> str:
    """The same line with the visit and what the customer wants (27 Dec 2026): "... read the chat. Wants another time. Visit: Mon 28 Dec, 11:00 am"."""
    local = starts_at.astimezone(texts.IST)
    return f"{REQUEST_CHANGED}. {_WISHES[wish]}. Visit: {local:%a} {local.day} {local:%b}, {local.hour % 12 or 12}:{local:%M} {'am' if local.hour < 12 else 'pm'}"


def _words(item: dict[str, Any]) -> str:
    """What they wrote; a thank-you right behind a clear cancel nobody answered yet stands for that cancel."""
    text = str(item.get("text") or "")
    earlier = item.get("earlier") or []
    return str(earlier[-1]) if earlier and visit_intent.only_thanks(text) and visit_intent.read(str(earlier[-1])) == "cancel" else text


def is_choice(text: str) -> bool:
    return _CHOICE.match(text) is not None


def team_line(item: dict[str, Any]) -> str | None:
    """The line for the team when a customer could not be answered, by the same reading `handle` goes by; None: nothing about the visit."""
    text = _words(item)
    intent = visit_intent.read(text)
    if item.get("unread") is True and (intent in ("cancel", "not_wanted") or _CHOICE.match(text) and (item.get("move_offer") is True or item.get("which_open") is True)):
        return REQUEST_CHANGED
    if intent in ("cancel", "not_wanted"):
        if item.get("about_visit") is False and visit_intent.cancel_wish(text) != "cancel_visit":   # it may be about what the shop said last
            return REQUEST_CHANGED
        return changed_line("cancel", _parse(item["visit_at"]))
    if intent == "move" or (item.get("move_offer") is True and _CHOICE.match(text)):
        return changed_line("move", _parse(item["visit_at"]))
    return REQUEST_CHANGED if intent == "unsure" or _asked_before(item) or (item.get("which_open") is True and _CHOICE.match(text)) else None


def _asked_before(item: dict[str, Any]) -> bool:
    """An earlier message, still unanswered, was about cancelling or moving the visit."""
    return any(visit_intent.read(str(text)) is not None for text in item.get("earlier") or [])


def _by_a_person(have: dict[str, Any]) -> bool:
    """A request is open, or the shop saved no opening hours: "change" and "cancel" are for the team (also after it dealt with the request)."""
    return have.get("request_open") is True or have.get("no_hours") is True


def _last_said(item: dict[str, Any]) -> str:
    """The message right before this one, when it was ours; else nothing."""
    history = item.get("history")
    last = history[-1] if isinstance(history, list) and history else None
    return str(last.get("text") or "") if isinstance(last, dict) and last.get("who") == "business" else ""


def _our_last(item: dict[str, Any]) -> str:
    """Our last message, whatever the customer wrote after it ("Cancel", then "cancel")."""
    history = item.get("history")
    return next((str(t.get("text") or "") for t in reversed(history if isinstance(history, list) else []) if isinstance(t, dict) and t.get("who") == "business"), "")


_LETTERS = {"te": re.compile("[\u0c00-\u0c7f]"), "hi": re.compile("[\u0900-\u097f]"), "kn": re.compile("[\u0c80-\u0cff]")}


def _language_said(text: str) -> str:
    """The language one of our own messages is written in: by its letters (English words, an address and a link stand in every one of them)."""
    count, language = max((len(letters.findall(text)), language) for language, letters in _LETTERS.items())
    return language if count >= 10 else "en"


def _parse(value: Any) -> datetime:
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


class BookingFlow:
    def __init__(self, repository: BookingRepository, visit_confirm: bool = False) -> None:
        self._repo = repository
        self._visit_confirm = visit_confirm   # VISIT_CONFIRM_WHATSAPP: the confirmation is a message of its own (or cannot go): the answer in the chat promises none

    def handle(self, token: str, item: dict[str, Any]) -> BookingReply | None:
        """`visit_words` (visit_words.py): the customer has a booked visit we wrote to them about, and the business may have automatic replies off: only that visit is spoken about, a new booking is not begun and a number
        counts only as the answer to an offer of new times for it (`move_offer`) or to the question which visit (`which_open`)."""
        only_visit = item.get("visit_words") is True
        text = _words(item) if only_visit else str(item.get("text") or "")
        if not text.strip() or item.get("lead_id") is None:
            return None
        tenant, lead = uuid.UUID(str(item["tenant_id"])), uuid.UUID(str(item["lead_id"]))
        enquiry = uuid.UUID(str(item["enquiry_id"]))
        language: str = detect_owner_language(text)
        if _ONE_WORD.match(text) or _ONLY_NO.match(text):   # "CANCEL", "1": answered in the language of the message it answers
            language = _language_said(_our_last(item)) if language == "en" else language
        language = language if language in bt.TEMPLATES else "en"   # a customer in a language without words here gets English
        unread = only_visit and item.get("unread") is True   # a voice message came after it: it may take back what was written, so nothing is cancelled or moved
        choice = _CHOICE.match(text)
        late = item.get("late") is True
        if choice:
            if unread and (item.get("which_open") is True or item.get("move_offer") is True):
                return self._tell(token, tenant, lead, enquiry, language)
            if not only_visit or item.get("which_open") is True:
                named = self._repo.visit_wish(token, enquiry, "number", int(choice.group(1)))
                if named.get("status") not in ("none", "late"):
                    return self._visit_answer(token, tenant, lead, enquiry, language, named)
                late = late or named.get("status") == "late"
            if only_visit and item.get("move_offer") is not True:
                return None
            return self._choose(token, tenant, lead, int(choice.group(1)), enquiry, language, moving=item.get("move_offer") is True, late=late)
        if _ONLY_NO.match(text):
            return self._answered_no(token, tenant, lead, language, item)
        intent = visit_intent.read(text)
        if intent in ("cancel", "not_wanted") and not unread:
            found = self._repo.visit_wish(token, enquiry, visit_intent.cancel_wish(text))
            if found.get("status") == "no_visit" and (intent == "not_wanted" or found.get("linked") is False):
                return None
            if found.get("wish") == "tell" and found.get("status") in ("visit", "which"):   # the database could not be sure that the visit is meant: a person reads the chat
                self._note(token, enquiry, REQUEST_CHANGED)
            return self._visit_answer(token, tenant, lead, enquiry, language, found)
        if intent == "move":
            return self._visit_answer(token, tenant, lead, enquiry, language, self._repo.visit_wish(token, enquiry, "move"))
        if intent in ("unsure", "cancel", "not_wanted") or (only_visit and _asked_before(item)):   # "do not cancel", "cancel my order", "Cancel" and then "sorry, I will come": nothing is changed
            return self._tell(token, tenant, lead, enquiry, language)
        if _BOOK.search(text) and not only_visit:
            return self._offer(token, tenant, lead, language, enquiry, cannot=bool(_CANNOT.search(text)) and not _BOOK_ONE.search(text))
        return None

    # ------------------------------------------------------------------------------------------------------------------------------
    def _say(self, kind: bt.Kind, language: str, **kw: Any) -> BookingReply:
        text = bt.render(kind, language, **kw)
        gloss = bt.render(kind, "en", **kw) if language != "en" else None
        if self._visit_confirm and kind in ("booked", "moved"):
            text = confirm_texts.without_promise(text, language)
            gloss = confirm_texts.without_promise(gloss, "en") if gloss is not None else None
        return BookingReply(text=text, language=language, gloss_en=gloss, hold=not bt.is_approved(language))

    def _tell(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, enquiry: uuid.UUID, language: str) -> BookingReply | None:
        """Nothing is changed: they hear which visit they have and the two words, and a person reads the chat."""
        found = self._repo.visit_wish(token, enquiry, "tell")
        if found.get("status") == "no_visit":
            return None
        if found.get("status") != "late":   # (_late writes its own line)
            self._note(token, enquiry, REQUEST_CHANGED)
        return self._visit_answer(token, tenant, lead, enquiry, language, found)

    def _answered_no(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, language: str, item: dict[str, Any]) -> BookingReply | None:
        """A bare "వద్దు" cancels nothing by itself. Right after our own message that explains CANCEL, a customer who has a visit hears which visit it is and the two words; anywhere else it is an ordinary message."""
        said = _last_said(item)
        if "RESCHEDULE" not in said or "CANCEL" not in said:
            return None
        have = self._repo.next_visit(token, tenant, lead)
        return self._say("have_visit", language, starts_at=_parse(have["starts_at"])) if have.get("visit_id") is not None else None

    def _visit_answer(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, enquiry: uuid.UUID, language: str, found: dict[str, Any]) -> BookingReply | None:
        """What the database found (and, for a clear cancel, did) for this message: public.scheduler_visit_wish (migration 20261231998848)."""
        status = found.get("status")
        if status in ("newer", "wait"):
            raise NotNow
        if status == "late":
            return self._late(token, enquiry, language, found)
        if status == "cancelled":
            return self._say("cancelled", language, starts_at=_parse(found["starts_at"]))
        if status == "which":
            return self._say("which", language, slots=[_parse(v["starts_at"]) for v in found.get("visits") or []])
        if status == "off":   # the assistant may not cancel here: the visit stays, the team is told
            return self._to_team(token, enquiry, changed_line("cancel", _parse(found["starts_at"])), language, "team_told")
        if status == "visit":
            if found.get("wish") == "move":
                return self._move(token, tenant, lead, enquiry, language, found)
            return self._say("have_visit", language, starts_at=_parse(found["starts_at"]))
        return self._to_team(token, enquiry, REQUEST_CHANGED, language, "team_told") if _by_a_person(found) else self._say("no_visit", language)

    def _late(self, token: str, enquiry: uuid.UUID, language: str, found: dict[str, Any], without: str | None = None) -> BookingReply | None:
        """Read hours late, or the visit's time passed meanwhile: nothing is changed and nothing is said, a person reads the chat. Without a visit there is nothing to tell (an ordinary message), unless there is a line for that case (`without`)."""
        wish = found.get("wish")
        line = without if found.get("starts_at") is None else changed_line(wish, _parse(found["starts_at"])) if wish in ("cancel", "move") else REQUEST_CHANGED
        if line is None:
            return None
        if not self._note(token, enquiry, line):
            raise RuntimeError("the team could not be told")   # tried again
        return BookingReply(text="", language=language, gloss_en=None, hold=False, late=True)

    def _move(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, enquiry: uuid.UUID, language: str, found: dict[str, Any], kind: bt.Kind = "offer") -> BookingReply:
        answer = self._repo.offer_slots(token, tenant, lead, language, uuid.UUID(str(found["visit_id"])))
        if answer.get("reason") == "off":   # not moved by itself: the team is told
            return self._to_team(token, enquiry, changed_line("move", _parse(found["starts_at"])), language, "team_told")
        return self._times(token, enquiry, language, answer, kind, moving=True, line=changed_line("move", _parse(found["starts_at"])))

    def _offer(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, language: str, enquiry: uuid.UUID, *, kind: bt.Kind = "offer", cannot: bool = False) -> BookingReply | None:
        have = self._repo.next_visit(token, tenant, lead)
        if have.get("visit_id") is not None:
            return self._say("have_visit", language, starts_at=_parse(have["starts_at"]))
        if cannot:
            return None   # "I can't visit" with nothing booked: no request, no times
        answer = self._repo.offer_slots(token, tenant, lead, language, None)
        if answer.get("reason") == "off":
            return None   # the business has not let the assistant book: the usual reply goes on
        return self._times(token, enquiry, language, answer, kind, moving=False)

    def _times(self, token: str, enquiry: uuid.UUID, language: str, answer: dict[str, Any], kind: bt.Kind, *, moving: bool, line: str = REQUEST) -> BookingReply:
        offered = [_parse(s["starts_at"]) for s in answer.get("offered") or []]
        if offered:
            return self._say(kind, language, slots=offered)
        if answer.get("reason") == "no_hours":   # the shop saved no opening hours, so no time can be called free or full: a person confirms (migration 20261231998799)
            return self._to_team(token, enquiry, REQUEST_CHANGED if moving else REQUEST, language, "team_told" if moving else "request_passed")
        if answer.get("reason") == "no_visit":
            return self._say("no_visit", language)
        return self._to_team(token, enquiry, line, language, "none")   # nothing free: the text says that somebody will write, so somebody has to know

    def _note(self, token: str, enquiry: uuid.UUID, line: str) -> bool:
        try:
            noted = self._repo.note(token, enquiry, True, "follow_up", line, None, None)
        except TokenRejected:
            raise
        except RepositoryError as exc:
            logger.warning("booking: a visit request could not be written down (%s)", exc.__class__.__name__)
            return False
        return noted.get("outcome") in ("recorded", "updated")

    def _to_team(self, token: str, enquiry: uuid.UUID, line: str, language: str, said: bt.Kind) -> BookingReply:
        """One open item for the team FIRST (a newer message updates it), then the reply."""
        return self._say(said if self._note(token, enquiry, line) else "not_passed", language)   # nobody would see it: nothing is promised

    def _choose(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, choice: int, enquiry: uuid.UUID, language: str, *, moving: bool = False, late: bool = False) -> BookingReply | None:
        """A number that is read hours late may still have its time (the customer asked for exactly that): booked or moved, they hear it. Anything else about it is late: an item for the team, no message."""
        # one stable id per customer message: a retry of the same message books the same visit once
        visit_id = uuid.uuid5(uuid.NAMESPACE_URL, f"sme-ai-appointment:{tenant}:{lead}:{enquiry}")
        answer = self._repo.book_choice(token, tenant, lead, choice, visit_id)
        status = answer.get("status")
        if status == "booked":
            said = self._say("moved" if answer.get("moved") else "booked", language, starts_at=_parse(answer["starts_at"]))
            return replace(said, confirmed=self._confirmed(token, tenant, answer))
        have = {"starts_at": answer.get("starts_at"), "wish": "move"}
        if late and (moving or status in (*_AGAIN, "have_visit", "no_visit")):
            if have["starts_at"] is None:
                have = self._repo.visit_wish(token, enquiry, "move")
            return self._late(token, enquiry, language, have, REQUEST_CHANGED if moving else REQUEST)
        if status == "have_visit":   # the shop booked one meanwhile: no second visit
            return self._say("have_visit", language, starts_at=_parse(answer["starts_at"]))
        if status == "no_visit":   # the shop cancelled the visit that was to be moved: a person decides
            return self._to_team(token, enquiry, changed_line("move", _parse(have["starts_at"])) if have["starts_at"] else REQUEST_CHANGED, language, "team_told")
        again: bt.Kind | None = _AGAIN.get(str(status))
        if moving:   # that time cannot be had, the offer is too old, or the number was not in it: the times again, for the same visit
            found = self._repo.visit_wish(token, enquiry, "move")
            if again is not None and found.get("status") == "visit":
                return self._move(token, tenant, lead, enquiry, language, found, again)
            return self._visit_answer(token, tenant, lead, enquiry, language, found)
        if again is not None:
            return self._offer(token, tenant, lead, language, enquiry, kind=again) or self._to_team(token, enquiry, REQUEST, language, "none")
        return None   # no open offer, a number that was not offered, or the business switched it off: it is an ordinary message

    def _confirmed(self, token: str, tenant: uuid.UUID, answer: dict[str, Any]) -> bool:
        """VISIT_CONFIRM_WHATSAPP: the confirmation (day, time, address, map) goes right now as the one answer. False when it cannot go or waits for an OK: then the short answer goes."""
        due, send = getattr(self._repo, "visit_confirmations_due", None), getattr(self._repo, "visit_confirmation_send", None)
        if answer.get("confirmed") is True:
            return True   # the same message again: its confirmation went the first time
        if not self._visit_confirm or due is None or send is None or answer.get("visit_id") is None:
            return False
        try:
            row = next((x for x in due(token, tenant) if str(x.get("visit_id")) == str(answer["visit_id"])), None)
            sent = send(token, send_args(tenant, row, moved=answer.get("moved") is True)) if row is not None else {}
        except TokenRejected:
            raise
        except (KeyError, ValueError, RepositoryError) as exc:
            logger.warning("booking: the confirmation could not be sent as the answer (%s)", exc.__class__.__name__)
            return False
        return sent.get("status") == "queued" and sent.get("result") == "sent"
