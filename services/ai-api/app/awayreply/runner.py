# ruff: noqa: E501
"""The worker's "assistant is away" step: for each customer message the database says nobody will answer by itself, send the Owner's saved text (or the built-in sentence) through the outbox, which applies
every per-message rule again. Counts only are logged: no name, no number, no word of a conversation."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from app.awayreply.repository import AwayReplyRepository
from app.awayreply.texts import choose
from app.claim_waits import put_back
from app.tenancy.repository import TokenRejected

logger = logging.getLogger("app.awayreply.runner")
LIMIT = 5


@dataclass
class Result:
    seen: int = 0
    sent: int = 0
    skipped: int = 0
    failed: int = 0   # of the skipped: could not be handled, waits for its next try


class AwayReplyRunner:
    def __init__(self, repository: AwayReplyRepository) -> None:
        self._repository = repository

    def run(self, token: str) -> Result:
        result = Result()
        for item in self._repository.pending(token, LIMIT):
            result.seen += 1
            enquiry: uuid.UUID | None = None
            try:
                enquiry = uuid.UUID(str(item["enquiry_id"]))
                text, language = choose(item.get("texts"), item.get("main_language"))
                out = self._repository.submit(token, enquiry, text, language)
            except TokenRejected:
                raise
            except Exception as exc:   # one message never stops the others: it waits and is offered again until its 24 hours are over
                logger.error("away reply: one message was refused (%s)", exc.__class__.__name__)
                result.skipped += 1
                result.failed += 1
                if enquiry is not None:
                    put_back(self._repository, token, "away_reply", enquiry)
                continue
            if out.get("outcome") == "submitted":
                result.sent += 1
            else:
                result.skipped += 1
        if result.seen:
            logger.info("away reply: seen=%d sent=%d skipped=%d failed=%d", result.seen, result.sent, result.skipped, result.failed)
        return result
