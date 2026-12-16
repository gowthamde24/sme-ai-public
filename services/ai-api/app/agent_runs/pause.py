"""The one refusal for "the AI allowance is used up" (job AK / K2): HTTP 429 `ai_paused_until`, with the time the AI features can be used again.

Only the AI features pause (the assistant, research, requirement drafting): quotes, orders, follow-ups and customers do not call anything here. The database decides
(the cap helpers every agent start and every model call already use now count the plan's daily AND monthly allowance); this module only words the refusal and finds the time.
The time comes from the database (`ai_paused_until`, any member); if that read fails the next Indian midnight is used, which is never later than the truth is early."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from app.errors import ApiError

logger = logging.getLogger("app.agent_runs.pause")

IST = timezone(timedelta(hours=5, minutes=30))  # India has no daylight saving
CODE = "ai_paused_until"
MESSAGE = (
    "AI help is paused because this workspace's AI allowance for the period is used up. "
    "It starts again at the time shown. Quotes, orders, follow-ups and customers keep working."
)


def next_india_midnight(now: datetime | None = None) -> datetime:
    local = (now or datetime.now(UTC)).astimezone(IST)
    return datetime.combine(local.date() + timedelta(days=1), datetime.min.time(), tzinfo=IST)


def _parse(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def resolve_until(today_repo: Any, token: str, tenant_id: uuid.UUID | None) -> datetime:
    """When the AI is back: the database's answer, else the next Indian midnight."""
    try:
        until = (
            _parse(today_repo.paused_until(token, tenant_id)) if today_repo and tenant_id else None
        )
    except Exception as exc:  # a read that fails must not hide the refusal
        logger.warning("paused_until read failed: %s", exc.__class__.__name__)
        until = None
    return until or next_india_midnight()


def paused_until_or_none(
    today_repo: Any, token: str, tenant_id: uuid.UUID | None
) -> datetime | None:
    """The time the AI is back if the allowance is used up NOW, else None. A read that fails is 'not paused' (the cost reservation enforces the cap anyway, before any model call)."""
    try:
        until = (
            _parse(today_repo.paused_until(token, tenant_id)) if today_repo and tenant_id else None
        )
    except Exception as exc:
        logger.warning("paused_until read failed: %s", exc.__class__.__name__)
        return None
    return until if until is not None and until > datetime.now(UTC) else None


def runs_reopen_at(today_repo: Any, token: str, tenant_id: uuid.UUID | None) -> datetime | None:
    """When the assistant takes requests again after the hourly run limit (30 a business an hour), or None when it is not known (a read that fails is "not known": the sentence then says "in a few minutes")."""
    try:
        at = _parse(today_repo.runs_reopen_at(token, tenant_id)) if today_repo and tenant_id else None
    except Exception as exc:
        logger.warning("runs_reopen_at read failed: %s", exc.__class__.__name__)
        return None
    return at if at is not None and at > datetime.now(UTC) else None


PAYER_MESSAGE = (
    "Your assistant needs a short rest today. Your balance is safe. We have been told and will raise your limit."
)  # a workspace that has topped up (14 Dec 2026): calm and true; the web shows its own te/hi/kn words for extra.payer


def is_payer(today_repo: Any, token: str, tenant_id: uuid.UUID | None) -> bool:
    """True when the workspace has a top-up with money left (the database decides). A read that fails is "not a payer": the plain refusal is still true."""
    try:
        return bool(today_repo.is_payer(token, tenant_id)) if today_repo and tenant_id else False
    except Exception as exc:
        logger.warning("is_payer read failed: %s", exc.__class__.__name__)
        return False


def paused_error(until: datetime, payer: bool = False) -> ApiError:
    extra: dict[str, Any] = {"until": until.astimezone(UTC).isoformat().replace("+00:00", "Z")}
    if payer:
        extra["payer"] = True
    return ApiError(429, CODE, PAYER_MESSAGE if payer else MESSAGE, extra=extra)
