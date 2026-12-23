"""What one free workspace may spend on paid speech in a day (9 Dec 2026, for the opening of sign-up). Claude has its own allowance in the database; speech has these two daily limits:

  BROWSER_VOICE_PAYER_DAY_SECONDS  Live talk and voice typing for a workspace that has topped up and has money left (0: the free day). Needs BROWSER_VOICE_FREE_DAY_SECONDS.
  BROWSER_VOICE_FREE_DAY_SECONDS   Live talk and voice typing: a shorter talking day for a workspace on a free plan (0: the same day as everyone, BROWSER_VOICE_DAY_SECONDS)
  FREE_TALK_PLATFORM_DAY_SECONDS   all free workspaces together, a day (app/browser_voice/free_talk.py, which also counts each person over all their workspaces). Works only when BROWSER_VOICE_FREE_DAY_SECONDS is set
  SPEND_LIMIT_PLANS                the plan ids that count as free (comma separated; empty: every plan). Plan names are data, never in the code (scripts/plans_check.py)
  VOICE_PREVIEW_DAY_RENDERS        "Hear it" beside each voice: new renders a day per workspace (0: no daily limit)
  SPEND_LIMIT_EXEMPT_TENANTS       workspace ids (comma separated) neither limit applies to: the owner's own

Both limits are 0 unless set. A settings change that opens sign-up must set them (tests/test_spend_limits.py)."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from typing import Any, Literal

from app.browser_voice.free_talk import PersonLedger
from app.browser_voice.limits import Ledger

log = logging.getLogger("app.spend_limits")


def plans(text: str) -> frozenset[str]:
    return frozenset(part.strip() for part in text.split(",") if part.strip())


def exempt(text: str) -> frozenset[uuid.UUID]:
    """The ids of SPEND_LIMIT_EXEMPT_TENANTS; a word that is not an id stops the start (a typo would silently limit the owner)."""
    return frozenset(uuid.UUID(part.strip()) for part in text.split(",") if part.strip())


def apply_talk_day(runtime: Any, ctx: Any) -> Literal["everyone", "free", "payer", "unknown"]:
    """Gives the talking-time ledger this workspace's own day before it is asked anything (blocking: it reads the plan). A plan that cannot be read counts as free: the shorter day, asked again next time.
    Returns whose day it is: everyone's (no free limit: the setting is off, an exempt workspace, a paid plan), a free one, one that topped up, or unknown (the plan or the top-up could not be read)."""
    bv = runtime.browser_voice
    if bv is None or not bv.free_day_seconds or ctx.tenant.id in bv.exempt_tenants:
        return "everyone"
    free, unread, payer = True, False, False
    if bv.limited_plans:
        try:
            free = runtime.repository.get_plan(ctx.principal.token, ctx.tenant.id).plan in bv.limited_plans
        except Exception as err:  # noqa: BLE001
            log.warning("talk_day_plan_unread tenant=%s error=%s", ctx.tenant.id, err.__class__.__name__)
            unread = True
    day = bv.free_day_seconds if free else None
    if free and bv.payer_day_seconds:
        try:
            if runtime.today.is_payer(ctx.principal.token, ctx.tenant.id):
                day, payer = bv.payer_day_seconds, True   # a workspace with a top-up and money left talks longer (14 Dec 2026)
        except Exception as err:  # noqa: BLE001
            log.warning("talk_day_payer_unread tenant=%s error=%s", ctx.tenant.id, err.__class__.__name__)
            unread = True
    bv.ledger.set_day_seconds(ctx.tenant.id, day)
    return "unknown" if unread else "payer" if payer else "free" if free else "everyone"


def talk_ledger(runtime: Any, ctx: Any) -> Ledger:
    """The ledger this person's talk in this workspace is counted in (blocking), with the workspace's own day set. A free workspace: the person's and the platform's free minutes count too (app/browser_voice/free_talk.py)."""
    bv = runtime.browser_voice
    kind = apply_talk_day(runtime, ctx)
    ledger: Ledger = bv.ledger
    if kind == "everyone" or bv.free_talk is None:
        return ledger
    return PersonLedger(ledger, bv.free_talk, ctx.principal.user_id, kind)
