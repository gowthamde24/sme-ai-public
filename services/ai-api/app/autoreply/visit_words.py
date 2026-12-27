# ruff: noqa: E501
"""RESCHEDULE and CANCEL after our own visit message (27 Dec 2026; migration 20261231998848; docs/contracts/appointments.md "When a customer answers our visit message").

Our confirmation asks for these words, so they are answered whatever the business's other switches are: automatic replies off, no AI employee on WhatsApp, the assistant off in this chat. The database hands over the messages
of customers who have a coming visit that we wrote to them about. The words are read, the times offered and the visit moved or cancelled by the fixed booking code (booking.py); no model is asked. A business that does not let
customers move a visit by themselves gets an open item instead and the customer hears that the team was told. A message about anything else is marked as seen and stays with the usual reply and its switches.

Nobody is left in silence: an answer that could not go (STOP, no number, a failure) puts an open item with the visit and the wish on the team's list. A message that is older than 2 hours when it is first read (`late`,
migration 20261231998856: the worker was down), or whose visit is over by then, is not answered and changes nothing: the team gets the open item, as for an unpaid account. The one exception is a number that chooses an offered
time (migration 20261231998859): it still has that time when the offer stands and the time is free. Counts only are logged."""

from __future__ import annotations

import logging
import uuid
from typing import Any, Protocol

from app.autoreply.booking import (
    CONFIRMED,
    LATE_NOTE,
    BookingFlow,
    BookingRepository,
    NotNow,
    is_choice,
    team_line,
)
from app.claim_waits import put_back
from app.tenancy.repository import TokenRejected

logger = logging.getLogger("app.autoreply.visit_words")
LIMIT = 20


class VisitWordsRepository(BookingRepository, Protocol):
    def visit_words_pending(self, token: str, limit: int) -> list[dict[str, Any]]: ...
    def visit_words_seen(self, token: str, enquiry_id: uuid.UUID) -> dict[str, Any]: ...
    def skip(self, token: str, enquiry_id: uuid.UUID, note: str) -> dict[str, Any]: ...
    def visit_words_submit(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None, hold: bool) -> dict[str, Any]: ...


class VisitWordsRunner:
    def __init__(self, repository: VisitWordsRepository, visit_confirm: bool = False) -> None:
        self._repository = repository
        self._booking = BookingFlow(repository, visit_confirm)

    def run(self, token: str) -> dict[str, int]:
        done = {"answered": 0, "team": 0, "other": 0, "failed": 0}
        for item in self._repository.visit_words_pending(token, LIMIT):
            try:
                done[self._one(token, item)] += 1
            except TokenRejected:
                raise
            except NotNow:   # left as it is: a newer message counts, or it is looked at again in the next tick
                continue
            except Exception as exc:   # one message never stops the others; the team knows of it now, and it is tried again
                logger.error("visit words: one message could not be handled (%s)", exc.__class__.__name__)
                done["failed"] += 1
                self._tell_team(token, item)
                put_back(self._repository, token, "auto_reply", uuid.UUID(str(item["enquiry_id"])))
        if any(done.values()):
            logger.info("visit words: answered=%d team=%d other=%d failed=%d", done["answered"], done["team"], done["other"], done["failed"])
        return done

    def _one(self, token: str, item: dict[str, Any]) -> str:
        enquiry = uuid.UUID(str(item["enquiry_id"]))
        late = item.get("late") is True   # older than 2 hours when first read, or the visit is over (migrations 20261231998856, 859): an answer now would be wrong
        number = late and item.get("move_offer") is True and is_choice(str(item.get("text") or ""))   # a late number may still have its time (859): the database checks the offer and the time
        if item.get("unpaid") is True or (late and not number):   # no message goes and nothing is changed, the team is told
            told = self._tell_team(token, item)
            if not told and team_line(item) is not None:
                raise RuntimeError("the team could not be told")   # tried again
            if told:   # the usual reply leaves it alone too; a message that is not about the visit stays with it, late or not
                self._repository.skip(token, enquiry, LATE_NOTE if late else "the account is read-only: the team was told")
            self._repository.visit_words_seen(token, enquiry)
            return "team" if told else "other"
        reply = self._booking.handle(token, {**item, "visit_words": True})
        if reply is None:
            self._repository.visit_words_seen(token, enquiry)
            return "other"
        if reply.late:   # it became late between the list and now
            self._repository.skip(token, enquiry, LATE_NOTE)
            self._repository.visit_words_seen(token, enquiry)
            return "team"
        if reply.confirmed:   # the visit confirmation went as the answer: one message, not two
            self._repository.skip(token, enquiry, CONFIRMED)
            self._repository.visit_words_seen(token, enquiry)
            return "answered"
        answer = self._repository.visit_words_submit(token, enquiry, reply.text, reply.language, reply.gloss_en, reply.hold)
        if answer.get("outcome") == "not_pending":   # answered by another worker
            return "other"
        if answer.get("outcome") == "submitted" and (answer.get("message") or {}).get("status") != "blocked":
            return "answered"   # (held: the reply itself waits for an OK on Today)
        self._tell_team(token, item)
        return "team"

    def _tell_team(self, token: str, item: dict[str, Any]) -> bool:
        """An open item with the visit and the wish; False when the message is not about the visit or it could not be written down. Never raises, except for a refused token."""
        try:
            line = team_line(item)
            if line is None:
                return False
            return self._repository.note(token, uuid.UUID(str(item["enquiry_id"])), True, "follow_up", line, None, None).get("outcome") in ("recorded", "updated")
        except TokenRejected:
            raise
        except Exception as exc:
            logger.error("visit words: the team could not be told (%s)", exc.__class__.__name__)
            return False
