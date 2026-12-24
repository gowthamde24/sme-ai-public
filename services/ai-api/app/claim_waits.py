# ruff: noqa: E501
"""A row of one of the worker's passes over all shops failed: the database is told, so the row waits 2, 4, 8 ... minutes before it is offered again and does not hold the places of the others
(migration 20261231998806). The caller has written its ERROR line already; this never raises, except for a refused token (we sign in again)."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from typing import Any

from app.tenancy.repository import TokenRejected

logger = logging.getLogger("app.claim_waits")


def put_back(repository: Any, token: str, kind: str, ref: uuid.UUID) -> None:
    call = getattr(repository, "claim_failed", None)   # (a repository without the call, a test's, has nothing to tell)
    if call is None:
        return
    try:
        call(token, kind, ref)
    except TokenRejected:
        raise
    except Exception as exc:   # the row is offered again on the next pass, as before
        logger.error("a failed row could not be put back: %s (%s)", kind, exc.__class__.__name__)


ENOUGH_TRIES = 5   # (half an hour) after this many tries a mail that some of the owners have is done: the address of the others does not work


def mail_owners(repository: Any, token: str, kind: str, tenant: uuid.UUID, item: dict[str, Any], send: Callable[[str], bool], mark: Callable[[], None]) -> bool:
    """One mail to every owner of a shop, then the mark. True: marked. Anything else waits longer each time (scheduler_mail_failed), with who has the mail already: when all have it and only the mark failed,
    the next try marks and sends nothing. `item` is the database's row: emails, wait_ref (which mail this is) and sent (0 nobody, 1 some, 2 all)."""
    emails = [str(e) for e in item.get("emails") or [] if isinstance(e, str) and "@" in e]
    sent = int(item.get("sent") or 0)
    if sent < 2 and emails:
        went = [_one(kind, send, address) for address in emails]
        sent = 2 if all(went) else max(sent, 1 if any(went) else 0)
    if sent == 2 and _marked(kind, mark):
        return True
    if sent < 2:
        logger.warning("%s: a mail did not reach every owner of a shop, it waits (%s)", kind, "refused" if emails else "no address")
    tries = _mail_failed(repository, token, kind, tenant, item, sent)
    return sent == 1 and tries >= ENOUGH_TRIES and _marked(kind, mark)


def _one(kind: str, send: Callable[[str], bool], address: str) -> bool:
    try:
        return bool(send(address))
    except TokenRejected:
        raise
    except Exception as exc:
        logger.error("%s: a mail could not be made (%s)", kind, exc.__class__.__name__)
        return False


def _marked(kind: str, mark: Callable[[], None]) -> bool:
    try:
        mark()
    except Exception as exc:   # also a refused token: the mails went out, so who has them is written down first
        logger.error("%s: a mail went out but could not be marked (%s)", kind, exc.__class__.__name__)
        return False
    return True


def _mail_failed(repository: Any, token: str, kind: str, tenant: uuid.UUID, item: dict[str, Any], sent: int) -> int:
    call = getattr(repository, "mail_failed", None)
    if call is None or not item.get("wait_ref"):
        return 0
    try:
        return int(call(token, kind, tenant, uuid.UUID(str(item["wait_ref"])), sent).get("tries") or 0)
    except TokenRejected:
        raise
    except Exception as exc:
        logger.error("a failed mail could not be put back: %s (%s)", kind, exc.__class__.__name__)
        return 0
