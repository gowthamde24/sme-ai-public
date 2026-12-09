"""What one free workspace may spend on paid speech in a day (9 Dec 2026, for the opening of sign-up). Claude has its own allowance in the database; speech has these two daily limits:

  BROWSER_VOICE_FREE_DAY_SECONDS   Live talk and voice typing: a shorter talking day for a workspace on a free plan (0: the same day as everyone, BROWSER_VOICE_DAY_SECONDS)
  VOICE_PREVIEW_DAY_RENDERS        "Hear it" beside each voice: new renders a day per workspace (0: no daily limit)
  SPEND_LIMIT_EXEMPT_TENANTS       workspace ids (comma separated) neither limit applies to: the owner's own

Both limits are 0 unless set. A settings change that opens sign-up must set them (tests/test_spend_limits.py)."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from typing import Any

log = logging.getLogger("app.spend_limits")
FREE_PLANS = frozenset({"early_access", "free_trial"})


def exempt(text: str) -> frozenset[uuid.UUID]:
    """The ids of SPEND_LIMIT_EXEMPT_TENANTS; a word that is not an id stops the start (a typo would silently limit the owner)."""
    return frozenset(uuid.UUID(part.strip()) for part in text.split(",") if part.strip())


def apply_talk_day(runtime: Any, ctx: Any) -> None:
    """Gives the talking-time ledger this workspace's own day before it is asked anything (blocking: it reads the plan). A plan that cannot be read counts as free: the shorter day, asked again next time."""
    bv = runtime.browser_voice
    if bv is None or not bv.free_day_seconds or ctx.tenant.id in bv.exempt_tenants:
        return
    try:
        plan = runtime.repository.get_plan(ctx.principal.token, ctx.tenant.id).plan
    except Exception as err:  # noqa: BLE001
        log.warning("talk_day_plan_unread tenant=%s error=%s", ctx.tenant.id, err.__class__.__name__)
        plan = "free_trial"
    bv.ledger.set_day_seconds(ctx.tenant.id, bv.free_day_seconds if plan in FREE_PLANS else None)
