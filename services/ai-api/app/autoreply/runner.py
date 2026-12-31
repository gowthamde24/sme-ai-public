"""The worker's automatic-reply step (job DY): take the messages that wait for an answer, ask the model for a reply, apply the standing rules (rules.py), hand the result to the OUTBOX through the database, which applies every
per-message rule again (consent, STOP, window, limits, switches, the content flags). Carried by the registered scheduler account's token. Counts only are logged: no name, no number, no word of a conversation."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast

from app.assistant.language import Language, detect_language
from app.autoreply import list_facts, location
from app.autoreply.booking import CONFIRMED, LATE_NOTE, BookingFlow, NotNow
from app.autoreply.drafter import Draft, Drafter
from app.autoreply.price_texts import PHOTO_WORDS
from app.autoreply.prices import HELD, Entry, Prices, asked, names_a_price
from app.autoreply.repository import AutoReplyRepository
from app.autoreply.rules import (
    MAX_REPLY_CHARS,
    asks_about_money,
    is_about_price,
    must_hand_over,
    needed_by_of,
    product_of,
    promises_follow_up,
)
from app.autoreply.send_on_request import SendOnRequestFlow
from app.claim_waits import put_back
from app.not_answered import questions as not_answered
from app.opening.honesty import ensure_honest, is_identity_question
from app.tenancy.repository import RepositoryError, TokenRejected
from app.whatsapp import optout

logger = logging.getLogger("app.autoreply.runner")
LIMIT = 5
# the short draft that waits for the owner when the assistant found no sure answer (never sent by itself); te, hi, kn are drafts the owner may change
WAIT_TEXT = {
    "en": "Thank you for your message. We will reply to you soon.",
    "te": "మీ message కి ధన్యవాదాలు అండి. త్వరలో reply ఇస్తాం.",
    "hi": "आपके मैसेज के लिए धन्यवाद जी। हम जल्द ही जवाब देंगे।",
    "kn": "ನಿಮ್ಮ ಮೆಸೇಜ್‌ಗೆ ಧನ್ಯವಾದಗಳು. ಬೇಗ ಉತ್ತರಿಸುತ್ತೇವೆ.",
}
NOTE_LINES = 80   # at most this many lines of the owner's notes reach one reply


def _received_since(value: Any, since: datetime) -> bool:
    """Did this message come at or after `since`? A time that is missing or cannot be read counts as before: nothing is sent on a guess."""
    try:
        at = datetime.fromisoformat(str(value))
    except ValueError:
        return False
    return at.tzinfo is not None and at >= since


@dataclass
class Result:
    seen: int = 0
    answered: int = 0
    held: int = 0
    skipped: int = 0
    failed: int = 0   # of the skipped: could not be handled, waits for its next try
    held_why: dict[str, int] = field(default_factory=dict)   # of the held: how many for each reason (a closed word, never a customer's words)


class AutoReplyRunner:
    def __init__(self, repository: AutoReplyRepository, drafter: Drafter, booking: BookingFlow | None = None, today: Callable[[], date] | None = None, employees_on: bool = False, send_on_request: SendOnRequestFlow | None = None, percent_guard: bool = False, lists_on: bool = False, keep_questions: bool = False, visit_confirm: bool = False, since: datetime | None = None) -> None:
        self._repository, self._drafter, self._employees_on = repository, drafter, employees_on
        self._percent_guard = percent_guard   # PERCENT_GUARD: a reply with a percent figure the owner never wrote is held for the Owner
        self._since = since   # AUTO_REPLY_SINCE: what came before the replies were switched on is left for the owner
        self._keep_questions = keep_questions   # COULD_NOT_ANSWER: a question the facts do not answer is written down for the shop
        self._lists_on = lists_on   # AUTO_REPLY_LISTS: the catalogue and the owner's lists are facts the reply may state (names, categories, availability; never a price)
        self._send_on_request = send_on_request   # SEND_ON_REQUEST: None = never looks (the flag is off)
        self._today = today or (lambda: (datetime.now(UTC) + timedelta(hours=5, minutes=30)).date())   # India time
        # the Postgrest repository also speaks the booking calls (appointment booking); a repository without them (a test's) has no booking flow
        self._booking: BookingFlow | None = booking if booking is not None else (BookingFlow(repository, visit_confirm) if hasattr(repository, "offer_slots") else None)  # type: ignore[arg-type]

    def run(self, token: str) -> Result:
        result = Result()
        for item in self._repository.pending(token, LIMIT):
            result.seen += 1
            enquiry = uuid.UUID(str(item["enquiry_id"]))
            try:
                self._one(token, enquiry, item, result)
            except TokenRejected:
                raise
            except NotNow:   # left as it is: a newer message counts, or it is looked at again in the next tick
                result.skipped += 1
            except Exception as exc:   # one message never stops the others: it waits and is offered again until its 24 hours are over
                logger.error("autoreply: one message could not be handled (%s)", exc.__class__.__name__)
                result.skipped += 1
                result.failed += 1
                put_back(self._repository, token, "auto_reply", enquiry)
        if result.seen:
            logger.info("autoreply: seen=%d answered=%d held_for_owner=%d skipped=%d failed=%d", result.seen, result.answered, result.held, result.skipped, result.failed)
        return result

    def _with_notes(self, token: str, item: dict[str, Any]) -> dict[str, Any]:
        """The owner's notes count as facts the assistant may state (job EB): one fact per line, as the owner wrote it. A read that fails leaves the approved facts as they were."""
        try:
            notes = self._repository.notes(token, uuid.UUID(str(item["tenant_id"])))
        except (KeyError, ValueError, RepositoryError):
            return item
        every = [" ".join(line.split()) for line in notes.splitlines() if line.strip()]
        # an answer the shop gave to a customer's question is one line with the question: whole, and also when it stands at the end of long notes
        answers = {i for i, line in enumerate(every) if not_answered.is_answer(line)}
        chosen = sorted([*sorted(answers)[:NOTE_LINES], *[i for i in range(len(every)) if i not in answers][: max(0, NOTE_LINES - len(answers))]])
        lines = [every[i][: 500 if i in answers else 300] for i in chosen]
        if not lines:
            return item
        return {**item, "facts": [*(item.get("facts") or []), *({"kind": "notes", "text": line} for line in lines)]}

    def _with_lists(self, token: str, item: dict[str, Any]) -> dict[str, Any]:
        """The catalogue and the owner's lists as facts (AUTO_REPLY_LISTS). A read that fails leaves the facts as they were; the model still never sees a price."""
        read = getattr(self._repository, "fact_pack", None) if self._lists_on else None   # (a repository without the call, a test's, has no lists to read)
        if read is None:
            return item
        try:
            lines = list_facts.facts_from(read(token, uuid.UUID(str(item["tenant_id"]))))
        except (KeyError, ValueError, RepositoryError):
            return item
        return {**item, "facts": [*(item.get("facts") or []), *lines]} if lines else item

    def _with_employee(self, token: str, item: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """EMPLOYEES (26 Nov 2026): (the item with the employee's words, whether somebody answers WhatsApp). WhatsApp is OPTIONAL: it is a responsibility an employee has when the owner ticks it. When no employee that is on has it, nothing is answered
        (False). The employee's words go into the prompt (never above the rules), its never-say words are checked on the reply. An unreadable employee leaves the item as it was (answered as before)."""
        if not self._employees_on or not hasattr(self._repository, "employee"):
            return item, True
        try:
            employee = self._repository.employee(token, uuid.UUID(str(item["tenant_id"])))   # (an optional method of the repository: EMPLOYEES)
        except (KeyError, ValueError, RepositoryError):
            return item, True
        if not employee:
            return item, False
        from app.employees import apply as employees_apply

        name = str(employee.get("name") or "").strip()
        return {**item, "employee": employees_apply.block(employee, channel="whatsapp"), "never_say": [str(w) for w in employee.get("never_say") or []], **({"assistant_name": name} if name and not employees_apply.is_default(employee) else {}), **({} if employees_apply.is_default(employee) else {"own_switch": True})}, True   # (own_switch: the main assistant's "Answer prices" does not count for it)

    def _one(self, token: str, enquiry: uuid.UUID, item: dict[str, Any], result: Result) -> None:
        if self._since is not None and not _received_since(item.get("received_at"), self._since):
            self._repository.skip(token, enquiry, "from before the replies were switched on")
            result.skipped += 1
            return
        refused = str(item.get("refused") or "")   # why no reply can go to this customer now (the database's own sending rules, migration 20261231998850); empty: one can
        if refused in ("not_a_customer", "erased"):
            self._not_asked(token, enquiry, refused, result)
            return
        item, answered_here = self._with_employee(token, item)
        if not answered_here:   # no AI employee replies on WhatsApp: the message is left for the owner, nothing is sent or drafted
            self._repository.skip(token, enquiry, "no AI employee replies on WhatsApp")
            result.skipped += 1
            return
        if optout.mentions_opt_out(str(item.get("text") or "")):   # (stops, 31 Dec 2026) a message that asks to stop inside a longer text, or a bare "don't send":
            self._hold_for_owner(token, enquiry, item, "mentions_stop", result)   # the customer is not stopped, but nothing goes by itself: a person looks
            return
        # a message about booking a visit is answered by code (free times, the number, reschedule, cancel): the database decides, the words are fixed
        booked = self._booking.handle(token, item) if self._booking is not None else None
        if booked is not None and booked.confirmed:   # the visit confirmation went as the answer: one message, not two
            self._repository.skip(token, enquiry, CONFIRMED)
            result.answered += 1
            return
        if booked is not None and booked.late:   # hours late: nothing is sent, the team has the item
            self._repository.skip(token, enquiry, LATE_NOTE)
            result.skipped += 1
            return
        if booked is not None:
            answer = self._repository.submit(token, enquiry, booked.text, booked.language, booked.gloss_en, booked.hold)
            message = answer.get("message") or {}
            if answer.get("outcome") != "submitted":
                result.skipped += 1
            elif booked.hold or message.get("status") == "needs_approval":
                result.held += 1
            else:
                result.answered += 1
            return
        # "where is the shop?" with a saved Google Maps link: FIXED words by code (the address, the hours, the saved link), through the same outbox call; unsure or no link: the usual reply
        if self._location(token, enquiry, item, result):
            return
        item = self._with_lists(token, self._with_notes(token, item))
        flow = self._send_on_request.handle(token, item, employee_may_send_media=bool((item.get("autonomy") or {}).get("may_send_media", True))) if self._send_on_request is not None else None
        if flow is not None and flow.sent:   # the photos went to the outbox as the reply (send-on-request): nothing more is drafted
            result.answered += 1
            return
        if refused:   # STOP, no number, the day's limit: the finished reply would be refused, so the model is not asked for one. What fixed code does (a booking, a cancellation) was done above and costs nothing
            self._not_asked(token, enquiry, refused, result)
            return
        request_held = flow is not None and flow.hold
        asking = {**item, "keep_questions": True} if self._keep_questions else item
        price_hold: str | None = None   # why a price question waits (prices.HELD): 'gst_not_said' shows the shop's one GST question
        if not request_held:
            done, price_hold = self._with_prices(token, enquiry, asking, result)
            if done:   # the customer asks what something costs, and the shop has saved it
                return
        draft = self._drafter.draft({**asking, "allowed_amounts": self._allowed_amounts(token, item)} if names_a_price(str(item.get("text") or "")) else asking)   # (prices are read only for a price question)
        if draft is None:   # never silent (29 Dec 2026): the message waits for the owner with a short fixed draft, never sent by itself; the reason is logged and kept
            why = str(getattr(self._drafter, "why", None) or "unusable")
            logger.warning("autoreply: no usable reply (%s): held for the owner", why)
            self._hold_for_owner(token, enquiry, item, why, result)
            return
        draft = self._honest(item, draft)
        reason = self._reason(item, draft, request_held=request_held)
        if reason is None and draft.money_hold:   # a price the owner wrote or saved: kept for one tap, never sent by itself
            reason = "asked_about_money"
        if reason in (None, "asked_about_money") and price_hold is not None:   # a price the reply may not tell: held, with its reason, so the owner gets the right button
            reason = price_hold
        self._hand_in(token, enquiry, item, draft, reason, result)

    def _hold_for_owner(self, token: str, enquiry: uuid.UUID, item: dict[str, Any], why: str, result: Result) -> None:
        """The assistant found no sure answer: a fixed short draft in the customer's language goes in HELD (reason 'uncertain': "The assistant was not sure about it. A person decides."), so
        the message shows as waiting and the owner writes the answer. Nothing is sent by itself."""
        lang = detect_language(str(item.get("text") or ""))
        lang = lang if lang in WAIT_TEXT else "en"
        answer = self._repository.submit(token, enquiry, WAIT_TEXT[lang], lang, WAIT_TEXT["en"], True)
        if answer.get("outcome") != "submitted":
            self._repository.skip(token, enquiry, f"no usable reply: {why}"[:60])
            result.skipped += 1
            return
        result.held += 1
        result.held_why[f"no_reply_{why}"] = result.held_why.get(f"no_reply_{why}", 0) + 1

    def _allowed_amounts(self, token: str, item: dict[str, Any]) -> list[int]:
        """The amounts (paise) a reply may state when it is held for the owner anyway: the ones the owner wrote in the notes and approved facts, and the saved prices."""
        from app.assistant.runner import draft_amounts

        found = {a for f in item.get("facts") or [] if isinstance(f, dict) for a in draft_amounts(str(f.get("text") or ""))}
        found |= {x * 100 for one in self._prices(token, item).entries for x in (one.low, one.high) if x}   # (_prices gives none when a read fails)
        return sorted(found)

    @staticmethod
    def _honest(item: dict[str, Any], draft: Draft) -> Draft:
        """"Are you a person / a robot / an AI?" is answered truthfully by code (owner, 20 Nov 2026), in every language and whatever the greeting setting is: the model's planned words never decide it."""
        said, gloss = ensure_honest(str(item.get("text", "")), draft.text, draft.gloss_en, draft.language, str(item.get("business") or "the business"))
        return replace(draft, text=said, gloss_en=gloss)

    def _reason(self, item: dict[str, Any], draft: Draft, *, request_held: bool = False, price_answered: bool = False, gst_rates: frozenset[str] = frozenset()) -> str | None:
        """Why this reply waits for the Owner; None: it may go."""
        reason = must_hand_over(str(item.get("text", "")), confidence=draft.confidence, model_wants_person=draft.wants_person, price_answered=price_answered)
        if reason is None and request_held:   # the customer asked for a quote or something that is about money: the Owner answers (send-on-request)
            reason = "send_on_request"
        if reason is None and item.get("never_say"):   # a reply with a word this employee never says is held for the owner, not sent
            from app.talk_training.guard import violates

            if violates(draft.text, list(item["never_say"])):
                reason = "never_say"
        if reason is None and self._percent_guard:   # a discount nobody promised: only a figure the owner wrote (notes, approved facts) may be said
            from app import percent_guard

            if percent_guard.violations(draft.text, percent_guard.allowed_from(str(f.get("text") or "") for f in item.get("facts") or []) | gst_rates):   # (the GST rate the shop saved, set by code)
                reason = "percent_guard"
        return reason

    def _with_prices(self, token: str, enquiry: uuid.UUID, item: dict[str, Any], result: Result) -> tuple[bool, str | None]:
        """(True, None): the message is done with. The customer asks what something costs: code reads the message, the model points at what is meant, and code writes the whole reply from fixed texts and the shop's
        own saved prices (prices.py). Whatever is not sure goes the way it always did: an ordinary reply without a price, held for the Owner; (False, why) carries the database's reason when the question names a price
        that may not be told ('gst_not_said', 'gst_unclear', 'two_prices', 'name_silenced', 'wholesale'), else (False, None)."""
        text, point = str(item.get("text") or ""), getattr(self._drafter, "pick", None)
        if point is None or not names_a_price(text):   # a price nobody asked for is never said: it is not even read
            return False, None
        if item.get("near_media") is True:   # 998871: the message is, quotes or follows a photo or video in this chat: it is about THAT piece, a person answers
            return False, None
        prices = self._prices(token, item)
        if not asked(text, prices) or is_identity_question(text):
            return False, prices.held_for(text)
        earlier = [str(t.get("text") or "") for t in (item.get("history") or [])[-4:] if isinstance(t, dict)]
        offered = prices.offered(text, *earlier)
        pick = prices.meant(point(item, offered, prices.closed), offered, text, earlier)
        chosen = prices.chosen(pick, offered)
        if chosen:   # "pattu saree price": never a semi, art or soft silk variety (review of #1863)
            chosen = prices.pure_silk(text, chosen)
            if not chosen or not prices.range_asked_ok(text, chosen) or not prices.rent_asked_ok(text, chosen):   # "starting price" of a single price; a rent of a price not saved as one
                return False, None
        if chosen:   # "laddu kg entha?" of a laddu saved per piece: that price is not the answer; "Class 5 yearly fee?": only the yearly one (#1854 review)
            same_unit = prices.in_unit(text, chosen)
            if same_unit is None:
                return False, "other_unit"
            chosen = same_unit
        reply = prices.reply(text, chosen, general=pick is not None and pick.general, photos=self._has_photos(token, item, chosen))
        if reply is None or len(reply.text) > MAX_REPLY_CHARS:
            return False, None
        if not all(one in self._prices(token, item).entries for one in chosen):   # read once more right before sending: a price, name, unit or GST changed meanwhile (#1854 review)
            return False, "changed"
        draft = Draft(reply.text, cast(Language, reply.language), reply.gloss_en, 1.0, False, chosen[0].name[:80] if len({one.name for one in chosen}) == 1 else None)
        reason = self._reason(item, draft, price_answered=True, gst_rates=frozenset(one.gst for one in chosen if one.gst))
        self._hand_in(token, enquiry, item, draft, reason, result, priced=reason is None)
        return True, None

    def _has_photos(self, token: str, item: dict[str, Any], chosen: tuple[Entry, ...]) -> bool:
        """May the reply offer photos? Only of ONE thing, and only when "send <name> photos" would really be answered with them (send-on-request)."""
        if self._send_on_request is None or len({(one.name, one.category) for one in chosen}) != 1 or not (item.get("autonomy") or {}).get("may_send_media", True):
            return False
        return self._send_on_request.has_photos(token, item, PHOTO_WORDS.replace("{name}", chosen[0].name))

    def _prices(self, token: str, item: dict[str, Any]) -> Prices:
        """The shop's saved prices; none when the owner turned prices off (for the main assistant, or for the employee that answers), when the database has no such function yet, or when anything could not be read."""
        read, switches = getattr(self._repository, "price_facts", None), getattr(self._repository, "assistant_switches", None)
        if read is None or not hasattr(self._repository, "submit_price"):
            return Prices()
        from app.employees import apply as employees_apply

        try:
            tenant = uuid.UUID(str(item["tenant_id"]))
            if self._employees_on and ("employee" not in item or not employees_apply.may_say_prices(str(item["employee"]))):
                return Prices()
            if not item.get("own_switch") and switches is not None and employees_apply.prices_off(switches(token, tenant)):
                return Prices()
            return Prices.read(read(token, tenant))
        except TokenRejected:
            raise
        except (KeyError, ValueError, RepositoryError):
            return Prices()

    def _hand_in(self, token: str, enquiry: uuid.UUID, item: dict[str, Any], draft: Draft, reason: str | None, result: Result, *, priced: bool = False) -> None:
        """The reply goes to the outbox, held when there is a reason."""
        answer: dict[str, Any] = {}
        if priced:
            try:
                answer = self._repository.submit_price(token, enquiry, draft.text, draft.language, draft.gloss_en)  # type: ignore[attr-defined]
            except TokenRejected:
                raise
            except RepositoryError as exc:   # the database does not agree, or could not be asked: the Owner sees it first (a reply that did arrive is no longer pending and is not taken twice)
                logger.warning("autoreply: the reply with a price was not accepted (%s)", exc.__class__.__name__)
                reason = "asked_about_money"
        submit_held = getattr(self._repository, "submit_held", None)   # (a test's repository may not have it: then as before)
        if not answer and reason in HELD and submit_held is not None:   # the database's own word for why a price waits: the app shows its button ('gst_not_said': the shop's one GST question)
            answer = submit_held(token, enquiry, draft.text, draft.language, draft.gloss_en, reason)
        answer = answer or self._repository.submit(token, enquiry, draft.text, draft.language, draft.gloss_en, reason is not None)
        message = answer.get("message") or {}
        if answer.get("outcome") != "submitted":
            result.skipped += 1
        elif reason is not None or message.get("status") == "needs_approval":
            result.held += 1
            why = reason or "flagged"
            result.held_why[why] = result.held_why.get(why, 0) + 1
            logger.info("autoreply: a reply is held (%s)", why)
            self._note(token, enquiry, item, draft)
            if self._keep_questions:
                self._write_down(token, enquiry, item, draft)
        else:
            result.answered += 1
            self._note(token, enquiry, item, draft)
            if self._keep_questions:
                self._write_down(token, enquiry, item, draft)

    def _not_asked(self, token: str, enquiry: uuid.UUID, refused: str, result: Result) -> None:
        self._repository.skip(token, enquiry, f"not asked: {refused}"[:60])
        result.skipped += 1

    def _location(self, token: str, enquiry: uuid.UUID, item: dict[str, Any], result: Result) -> bool:
        """True when the message was a sure location request and the fixed reply went to the outbox (or was refused there). A repository without the call (a test's), a read that fails or a workspace without a
        saved link: False, and nothing was done."""
        text = str(item.get("text") or "")
        read = getattr(self._repository, "shop_place", None)
        if read is None or not location.asks_for_location(text):
            return False
        if must_hand_over(text, confidence=1.0, model_wants_person=False) is not None:   # the standing hand-over rules come first: a person, money or a complaint is never answered with the fixed reply
            return False
        try:
            place = read(token, uuid.UUID(str(item["tenant_id"])))
        except TokenRejected:
            raise
        except (KeyError, ValueError, RepositoryError):
            return False
        reply = location.reply_for(text, place if isinstance(place, dict) else None)
        if reply is None:
            return False
        submit_location = getattr(self._repository, "submit_location", None)   # (the database ignores only the shop's own saved address and link when it flags the words; a test's repository may not have it)
        if submit_location is not None:
            answer = submit_location(token, enquiry, reply.text, reply.language, reply.gloss_en)
        else:
            answer = self._repository.submit(token, enquiry, reply.text, reply.language, reply.gloss_en, False)
        message = answer.get("message") or {}
        if answer.get("outcome") != "submitted":
            result.skipped += 1
        elif message.get("status") == "needs_approval":
            result.held += 1
        else:
            result.answered += 1
        return True

    def _write_down(self, token: str, enquiry: uuid.UUID, item: dict[str, Any], draft: Any) -> None:
        """The questions the facts do not answer, for the shop to answer once (app/not_answered). Not about money: a price is never told by this reply, the owner answers it (rules.py). Never breaks the reply."""
        text = str(item.get("text", ""))
        items = [q for q in not_answered.keep(list(draft.not_answered), [text], [str(item.get("customer_name") or "")]) if not asks_about_money(q["question"])]
        if not items:
            return
        try:
            self._repository.keep_questions(token, uuid.UUID(str(item["tenant_id"])), enquiry, items)  # type: ignore[attr-defined]
        except TokenRejected:
            raise
        except (AttributeError, KeyError, ValueError, RepositoryError) as exc:
            logger.warning("autoreply: a question could not be written down (%s)", exc.__class__.__name__)

    def _note(self, token: str, enquiry: uuid.UUID, item: dict[str, Any], draft: Any) -> None:
        """A promise made in a chat is written down AT ONCE (owner, 16 Nov 2026): what the reply promised, by when the customer needs it, and the product they asked about. Never breaks the reply: a failure is a log line."""
        text = str(item.get("text", ""))
        promise = bool(draft.promises) or promises_follow_up(draft.text)
        product = draft.interested_in or product_of(text)
        needed_by = needed_by_of(text, self._today())
        if not promise and product is None and needed_by is None:
            return
        kind = "price" if is_about_price(text, draft.text) else "follow_up"
        what = product or "product not clear"   # never the customer's raw words as a title (owner, 16 Nov 2026); the screen shows the customer's name and an "Open chat" button
        try:
            self._repository.note(token, enquiry, promise, kind if promise else None, what if promise else None, needed_by.isoformat() if needed_by else None, product)
        except TokenRejected:
            raise
        except RepositoryError as exc:
            logger.warning("autoreply: a promise could not be written down (%s)", exc.__class__.__name__)
