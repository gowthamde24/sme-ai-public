"""The first sentence a call of a "Call people" plan really says, for the call-plan card's `opening_line` (22 Dec 2026, staging call: the card showed the fixed "this is the AI assistant of ..." line while the call, rightly,
followed the workspace's "Say 'AI assistant' when greeting", which was off). It is made by app/telephony/call_opening.call_opening with an OutboundCall built as app/telephony/voicelink_routes.py builds it for a list call
(app/telephony/plivo_tasks.py places it as kind "goal": the tone of a Lead Desk call, the plan's job, no source, not the Owner's test call), and the greeting setting resolved for that job, as app/telephony/inbound_routes.phone_parts does: the card and the phone cannot drift apart. None when it
cannot be read: the card then shows no opening."""

from __future__ import annotations

import logging
import uuid
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.auth.deps import Runtime

logger = logging.getLogger(__name__)


def task_opening(runtime: Runtime, token: str, tenant_id: uuid.UUID, business: str, language: str, template: str | None) -> str | None:
    from app.how_speaks.routes import _pack_default_tone
    from app.opening import greeting
    from app.opening import resolve as opening
    from app.telephony import plivo_outbound
    from app.telephony import tone as tone_mod
    from app.telephony.call_opening import call_opening
    from app.telephony.inbound_routes import OutboundCall

    try:
        ctx: Any = SimpleNamespace(principal=SimpleNamespace(token=token), tenant=SimpleNamespace(id=tenant_id, name=business))
        doc = opening.talk_training_doc(runtime, ctx)
        job = greeting.JOB_OF_TASK_TEMPLATE.get(template or "")
        say_ai = greeting.resolved_for_job(doc, job)
        tone = tone_mod.for_task_call(tone_mod.effective_tone(doc, _pack_default_tone(runtime, ctx))[0])
        placed = OutboundCall(row_id=uuid.UUID(int=0), language=language, purpose="sales_followup", goal=None, opening_line=plivo_outbound.opening_for("goal", language, tone, source_tag=None), kind="goal", tone=tone, job=job)
        return call_opening(language, business=business, assistant=opening.saved_assistant_name(runtime, ctx), training=doc, say_ai=say_ai, outbound=placed)
    except Exception as exc:  # noqa: BLE001 - only the class is logged; the card then shows no opening
        logger.warning("task opening not made: %s", exc.__class__.__name__)
        return None
