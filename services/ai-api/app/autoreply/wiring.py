"""Builds the automatic WhatsApp reply from settings (job DY). OFF unless AUTO_REPLY_ENABLED=true and the model's key and name are set; a half-set configuration stays off and the log names what is missing (never a key)."""

from __future__ import annotations

import logging
from datetime import datetime

from app.autoreply.drafter import AnthropicDrafter
from app.autoreply.repository import PostgrestAutoReplyRepository
from app.autoreply.runner import AutoReplyRunner
from app.autoreply.send_on_request import SendOnRequestFlow
from app.autoreply.visit_words import VisitWordsRunner
from app.config import Settings
from app.ops.usage import UsageRecorder
from app.send_on_request.repository import PostgrestSendOnRequestRepository

logger = logging.getLogger("app.autoreply")


def since_of(value: str | None) -> datetime | None:
    """AUTO_REPLY_SINCE as a moment; None when it is missing, unreadable or has no zone."""
    try:
        moment = datetime.fromisoformat((value or "").strip())
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def build_auto_reply(settings: Settings, rest_url: str, anon_key: str, usage: UsageRecorder | None = None) -> AutoReplyRunner | None:
    if not settings.auto_reply_enabled:
        return None
    key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else ""
    model = settings.auto_reply_model or settings.llm_model or ""
    missing = [name for name, value in (("ANTHROPIC_API_KEY", key), ("AUTO_REPLY_MODEL or LLM_MODEL", model)) if not value]
    since = since_of(getattr(settings, "auto_reply_since", None))
    if since is None:
        missing.append("AUTO_REPLY_SINCE (a time with its zone)")
    if missing:
        logger.warning("automatic replies are off: %s", ", ".join(missing))
        return None
    flow = SendOnRequestFlow(PostgrestSendOnRequestRepository(rest_url, anon_key)) if bool(getattr(settings, "send_on_request", False)) else None   # SEND_ON_REQUEST
    return AutoReplyRunner(PostgrestAutoReplyRepository(rest_url, anon_key), AnthropicDrafter(key, model, usage=usage), employees_on=bool(getattr(settings, "employees", False)), send_on_request=flow, percent_guard=bool(getattr(settings, "percent_guard", False)), lists_on=bool(getattr(settings, "auto_reply_lists", False)), keep_questions=bool(getattr(settings, "could_not_answer", False)), visit_confirm=bool(getattr(settings, "visit_confirm_whatsapp", False)), since=since)


def build_visit_words(settings: Settings, rest_url: str, anon_key: str) -> VisitWordsRunner | None:
    """RESCHEDULE and CANCEL after our own visit message: fixed code, no model. On wherever a message that names these words can go: with the confirmation (VISIT_CONFIRM_WHATSAPP) or with the automatic replies."""
    confirm = bool(getattr(settings, "visit_confirm_whatsapp", False))
    if not confirm and not settings.auto_reply_enabled:
        return None
    return VisitWordsRunner(PostgrestAutoReplyRepository(rest_url, anon_key), visit_confirm=confirm)
