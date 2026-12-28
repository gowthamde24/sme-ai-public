"""Send on request inside the automatic WhatsApp reply (docs/contracts/send-on-request.md; behind SEND_ON_REQUEST, off by default: with no repository the runner never looks).

Before the model drafts a reply, a customer's message that CLEARLY asks for photos, the catalogue, one's own booking details or a quote (app.send_on_request.request) is put to the gate (app.send_on_request.gate)
with the facts gathered by `WorkerSources`. What this step does:
  * PHOTOS and CATALOGUE: when the gate says go and ONE active catalogue item is meant (app.send_on_request.matcher; the catalogue: the first photo of up to four items), one outbox message with those photos and a fixed
    caption (app.send_on_request.texts) takes the place of the model's reply; the outbox still applies consent, STOP, the 24-hour window, limits and content flags. No price, no "available": only the photos.
  * `asked_you` (money, or a quote that is not wholly from saved prices): the reply that is drafted next is HELD for the Owner.
  * everything else (`not_sent`, no single item meant, a booking (answered by the booking flow before this step), a quote ...): the usual reply goes on, unchanged, and one log row says why.
Every read or write that fails leaves the reply exactly as it would have been (a log line with the exception's name only). No customer word is stored: the log has the kind, the outcome and one closed reason."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any

from app.assistant.language import detect_owner_language
from app.autoreply import rules
from app.opening.honesty import is_identity_question, without_the_question
from app.outgoing import goal as goal_rules
from app.send_on_request import matcher, texts
from app.send_on_request.facts import (
    ConversationState,
    Found,
    Sources,
    WorkspaceSettings,
    facts_for,
)
from app.send_on_request.gate import KINDS, decide
from app.send_on_request.repository import SendOnRequestRepository
from app.send_on_request.request import mentions_opt_out, request_kind
from app.tenancy.repository import RepositoryError, TokenRejected

logger = logging.getLogger("app.autoreply.send_on_request")


@dataclass(frozen=True)
class FlowResult:
    hold: bool = False   # the reply that is drafted next waits for the Owner
    sent: bool = False   # photos went to the outbox as the reply: nothing more is drafted


class WorkerSources:
    """The facts, read with the scheduler account's token. A customer's message that is being answered arrived on WhatsApp inside the 24-hour window (the pending list holds nothing older), so the window is open and the
    customer wrote to us first; the database's outbox still applies consent, STOP, the window and the limits to every message it is given, whatever is assumed here."""

    def __init__(self, repository: SendOnRequestRepository, token: str) -> None:
        self._repo, self._token = repository, token
        self.match: matcher.Match | None = None   # what `found` resolved for this request (the flow reads it after the gate)

    def settings(self, tenant: uuid.UUID) -> WorkspaceSettings:
        raw = self._repo.worker_settings(self._token, tenant)
        types = raw.get("types") if isinstance(raw.get("types"), dict) else {}
        limit = raw.get("daily_limit_per_customer")
        return WorkspaceSettings(
            switches={k: bool((types.get(k) or {}).get("on")) for k in KINDS},  # type: ignore[union-attr]
            daily_limit=limit if isinstance(limit, int) and not isinstance(limit, bool) else 5,
            sending_connected=True,   # the message came in over this workspace's WhatsApp
        )

    def conversation(self, tenant: uuid.UUID, lead: uuid.UUID) -> ConversationState:
        return ConversationState(stopped=False, has_permission=True, window_open=True, template_approved=False)

    def sent_today(self, tenant: uuid.UUID, lead: uuid.UUID) -> int:
        return self._repo.worker_sent_today(self._token, tenant, lead)

    def found(self, tenant: uuid.UUID, lead: uuid.UUID, kind: Any, text: str) -> Found:
        if kind not in ("photos", "catalogue"):
            return Found()   # a booking is answered by the booking flow; a quote is never "wholly from saved prices" here, so it goes to the Owner
        items = self._repo.worker_items(self._token, tenant)
        self.match = matcher.catalogue_picks(items, text) if kind == "catalogue" else matcher.match_item(text, items)
        return Found(count=len(self.match.photo_ids) if self.match else 0)


class _Known:
    """The same sources with the settings already read once (so a failing read is told apart from a real "off")."""

    def __init__(self, inner: Sources, settings: WorkspaceSettings) -> None:
        self._inner, self._settings = inner, settings

    def settings(self, tenant: uuid.UUID) -> WorkspaceSettings:
        return self._settings

    def conversation(self, tenant: uuid.UUID, lead: uuid.UUID) -> ConversationState:
        return self._inner.conversation(tenant, lead)

    def sent_today(self, tenant: uuid.UUID, lead: uuid.UUID) -> int:
        return self._inner.sent_today(tenant, lead)

    def found(self, tenant: uuid.UUID, lead: uuid.UUID, kind: Any, text: str) -> Found:
        return self._inner.found(tenant, lead, kind, text)


class SendOnRequestFlow:
    def __init__(self, repository: SendOnRequestRepository) -> None:
        self._repo = repository

    def has_photos(self, token: str, item: dict[str, Any], asks: str) -> bool:
        """Would these words of the customer be answered with photos of one thing? False when it cannot be read (a refused token excepted)."""
        try:
            sources, tenant = WorkerSources(self._repo, token), uuid.UUID(str(item["tenant_id"]))
            return request_kind(asks) == "photos" and bool(sources.settings(tenant).switches.get("photos")) and sources.found(tenant, uuid.UUID(int=0), "photos", asks).count > 0
        except TokenRejected:
            raise
        except (KeyError, ValueError, RepositoryError):
            return False

    def handle(self, token: str, item: dict[str, Any], *, employee_may_send_media: bool = True, sources: Sources | None = None) -> FlowResult:
        """What to do with this message before the model drafts. Never raises (a refused token excepted: the worker must see it)."""
        try:
            text, lead_raw = str(item.get("text") or ""), item.get("lead_id")
            identity = is_identity_question(text) or is_identity_question(goal_rules.normalise(text))   # "are you a bot / is this AI / manishena ..."
            kind = request_kind(text) or (request_kind(without_the_question(text)) if identity else None)
            if kind is None or lead_raw is None:
                return FlowResult()
            plain = goal_rules.normalise(text)   # NFKC, zero-width removed, lower case, white space collapsed: EVERY check below reads the raw text AND this (2 Dec second review: "Call  me", zero-width and full-width letters)
            if mentions_opt_out(text):
                return FlowResult()   # stop / unsubscribe / "don't call" ANYWHERE in the message: nothing is sent; the usual path (the ingest's opt-out rules and the drafter) handles it
            only_hold = identity and kind != "quote"   # the identity question together with a photo request: NOTHING is sent, so the usual reply path runs and admits being an AI (ensure_honest); the gate is still asked, so money keeps its hold for the Owner
            if not only_hold and any(rules.asks_for_a_person(t) or rules.is_a_complaint(t) for t in (text, plain)):
                return FlowResult(hold=True)   # the customer asks for a person or complains: NOTHING is sent (money is the gate's: it logs it); the usual path drafts and holds it for the Owner with its own reason
            tenant, lead = uuid.UUID(str(item["tenant_id"])), uuid.UUID(str(lead_raw))
            source = sources or WorkerSources(self._repo, token)
            settings = source.settings(tenant)   # unreadable settings: the usual reply and NO log row (nothing is known: "not connected" would be false)
            facts = facts_for(_Known(source, settings), tenant, lead, kind, text, employee_may_send_media=employee_may_send_media)
            decision = decide(facts)
            if only_hold and decision.outcome != "asked_you":
                return FlowResult()
            outcome: str = decision.outcome
            reason: str | None = decision.reason
            sent = False
            if outcome in ("sent", "queued") and kind in ("photos", "catalogue") and isinstance(source, WorkerSources) and source.match is not None:
                outcome, reason, sent = self._send(token, item, kind, text, tenant, source.match)
            elif outcome in ("sent", "queued", "waiting_for_window"):
                outcome, reason = "not_sent", "nothing_to_send"   # nothing can be sent for this kind or request: say so, never "sent"
            what = [source.match.name] if isinstance(source, WorkerSources) and source.match and sent and source.match.name else []
            self._log(token, tenant, lead, kind, what, outcome, reason)
            return FlowResult(hold=outcome == "asked_you", sent=sent)
        except TokenRejected:
            raise
        except Exception as exc:  # noqa: BLE001 - a failing step never changes the reply
            logger.warning("send_on_request: left the reply as it was (%s)", exc.__class__.__name__)
            return FlowResult()

    def _send(self, token: str, item: dict[str, Any], kind: str, text: str, tenant: uuid.UUID, match: matcher.Match) -> tuple[str, str | None, bool]:
        language = detect_owner_language(text)
        line, lang, gloss = texts.caption(kind, language, match.name)
        answer = self._repo.worker_submit(token, uuid.UUID(str(item["enquiry_id"])), kind, line, lang, gloss or None, list(match.photo_ids))
        if answer.get("outcome") == "already":
            return "not_sent", "nothing_to_send", True   # these photos went to this person a moment ago, because of a phone call (migration 20261231998826): the message is answered, nothing more is written
        if answer.get("outcome") != "submitted":
            if answer.get("outcome") in ("refused", "skipped"):
                return "not_sent", "no_permission", False   # the outbox refused the photos (consent, STOP, a removed photo): nothing is marked done, so the usual reply path still runs
            return "not_sent", "nothing_to_send", False      # no longer pending: the usual path decides
        raw = answer.get("message")
        message: dict[str, Any] = raw if isinstance(raw, dict) else {}
        if message.get("status") == "needs_approval":
            return "asked_you", ("money" if message.get("reason") == "money" else None), True   # the outbox held it for a person (a content flag, or auto-send is off): the Owner approves
        return "sent", None, True

    def holds_the_reply(self, token: str, item: dict[str, Any], *, employee_may_send_media: bool = True, sources: Sources | None = None) -> bool:
        """Kept for callers that only ask whether to hold (never sends)."""
        return self.handle(token, item, employee_may_send_media=employee_may_send_media, sources=sources).hold

    def _log(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, kind: str, what: list[str], outcome: str, reason: str | None) -> None:
        try:
            self._repo.worker_log(token, tenant, lead, kind, what, outcome, reason)
        except TokenRejected:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("send_on_request: a log row was not written (%s)", exc.__class__.__name__)
