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


class OverRpc:
    """For a pass that calls the database without a repository of its own."""

    def __init__(self, rpc: Any) -> None:
        self._rpc = rpc

    def claim_failed(self, token: str, kind: str, ref: uuid.UUID) -> Any:
        return self._rpc.call(token, "scheduler_claim_failed", {"p_kind": kind, "p_ref": str(ref)})


ENOUGH_TRIES = 8   # (about four hours, for a support request, which waits at most half an hour, about two; the database counts from the first owner who has it) after this many tries a mail that some of the owners have is done: the address of the others does not work.
# It must stay well inside the 24 hours in which the mail service knows a mail again: until then the owner who has it gets nothing twice


def mail_owners(repository: Any, token: str, kind: str, tenant: uuid.UUID | None, item: dict[str, Any], send: Callable[[str], bool], mark: Callable[[], None], *, all_of_them: bool = False) -> bool:
    """One mail to every owner of a shop, then the mark. True: marked. Anything else waits longer each time (scheduler_mail_failed), with who has the mail already: when all have it and only the mark failed,
    the next try marks and sends nothing. `item` is the database's row: emails, wait_ref (which mail this is) and sent (0 nobody, 1 some, 2 all).
    all_of_them: never marked while one of the owners does not have it (the warning before a shop is erased)."""
    emails = [str(e) for e in item.get("emails") or [] if isinstance(e, str) and "@" in e]
    sent = 0 if all_of_them else int(item.get("sent") or 0)   # (then every try mails all the owners there are now)
    if sent < 2 and emails:
        went = [_one(kind, send, address) for address in emails]
        sent = 2 if all(went) else max(sent, 1 if any(went) else 0)
    if sent == 2 and _marked(kind, mark):
        return True
    if sent < 2:
        logger.warning("%s: a mail did not reach everybody it is for, it waits (%s)", kind, "refused" if emails else "no address")
    tries = _mail_failed(repository, token, kind, tenant, item, sent)
    if sent != 1 or tries < ENOUGH_TRIES or all_of_them:
        return False
    _mail_failed(repository, token, kind, tenant, item, 2)   # nobody gets it any more: written down first, so a mark that keeps failing never sends a second mail
    return _marked(kind, mark)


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


def _mail_failed(repository: Any, token: str, kind: str, tenant: uuid.UUID | None, item: dict[str, Any], sent: int) -> int:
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
