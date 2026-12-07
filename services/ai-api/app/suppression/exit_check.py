"""Asked before EVERY call and message (migration 20261231997875): is this number on the business's do-not-contact list? The list is asked by the number's keys (every key version), not through a contact, so a
number listed before the person was saved, or a person saved without keys, is still caught. Three answers and only one of them lets anything through:

  clear    not listed: go on.
  listed   do not dial, do not send (the database has also marked any contact that holds the number).
  unknown  we could not ask (no key ring, no repository, an unreadable number, the database did not answer): do not dial, do not send. Fail closed.

The number is never logged."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from typing import Literal

from app.suppression.keys import PHONE, KeyRing
from app.suppression.repository import SuppressionRepository

logger = logging.getLogger("app.suppression.exit_check")

State = Literal["clear", "listed", "unknown"]
ExitCheck = Callable[[str, uuid.UUID, str], State]


def exit_check(repo: SuppressionRepository | None, ring: KeyRing | None) -> ExitCheck:
    """The check with this deployment's repository and key ring. Without either, every answer is `unknown`."""

    def ask(token: str, tenant_id: uuid.UUID, phone: str) -> State:
        if repo is None or ring is None:
            logger.error("do-not-contact check unavailable: no key ring or no repository")
            return "unknown"
        keys = ring.match_keys(None, phone).get(PHONE)
        if not keys:
            return "unknown"
        try:
            listed = repo.exit_check(token, tenant_id, phone, keys)
        except Exception as exc:  # noqa: BLE001 - an answer we could not get is a refusal, never an escape into the caller
            logger.error("do-not-contact check failed: %s", type(exc).__name__)
            return "unknown"
        if listed is True:
            return "listed"
        return "clear" if listed is False else "unknown"

    return ask
