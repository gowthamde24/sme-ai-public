# ruff: noqa: E501
"""A row of one of the worker's passes over all shops failed: the database is told, so the row waits 2, 4, 8 ... minutes before it is offered again and does not hold the places of the others
(migration 20261231998806). The caller has written its ERROR line already; this never raises, except for a refused token (we sign in again)."""

from __future__ import annotations

import logging
import uuid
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
