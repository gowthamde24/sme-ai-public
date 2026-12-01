"""Send on request inside the automatic WhatsApp reply (docs/contracts/send-on-request.md; behind SEND_ON_REQUEST, off by default: with no repository the runner never looks).

Before the model drafts a reply, a customer's message that CLEARLY asks for photos, the catalogue, one's own booking details or a quote (app.send_on_request.request) is put to the gate (app.send_on_request.gate)
with the facts gathered by `WorkerSources`. What this step does today, and what it does not:
  * `asked_you` (money, or a quote that is not wholly from saved prices): the reply that is drafted next is HELD for the Owner. The log row says so.
  * `not_sent` (a switch is off, a daily limit, nothing to send ...): the usual reply goes on, unchanged. The log row says why.
  * `sent` / `queued` / `waiting_for_window`: NOTHING is sent here yet. Choosing WHICH catalogue item a customer means, and putting its photos into an outbox message, are not built (docs: reports/send-on-request-wiring-plan-1dec.md);
    until then `WorkerSources.found` reports nothing to send for photos and the catalogue, so the gate answers `nothing_to_send` and the usual reply goes on. A booking is answered by the booking flow before this step.
Every read or write that fails leaves the reply exactly as it would have been (a log line with the exception's name only). No customer word is stored: the log has the kind, the outcome and one closed reason."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from typing import Any

from app.send_on_request.facts import (
    ConversationState,
    Found,
    Sources,
    WorkspaceSettings,
    facts_for,
)
from app.send_on_request.gate import KINDS, decide
from app.send_on_request.repository import SendOnRequestRepository
from app.send_on_request.request import request_kind
from app.tenancy.repository import TokenRejected

logger = logging.getLogger("app.autoreply.send_on_request")


class WorkerSources:
    """The facts, read with the scheduler account's token. A customer's message that is being answered arrived on WhatsApp inside the 24-hour window (the pending list holds nothing older), so the window is open and the
    customer wrote to us first; the database's outbox still applies consent, STOP, the window and the limits to every message it is given, whatever is assumed here."""

    def __init__(self, repository: SendOnRequestRepository, token: str) -> None:
        self._repo, self._token = repository, token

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
        return Found()   # nothing is resolved yet (see the module note): photos and the catalogue have nothing to send; a quote is never "wholly from saved prices", so it goes to the Owner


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

    def holds_the_reply(self, token: str, item: dict[str, Any], *, employee_may_send_media: bool = True, sources: Sources | None = None) -> bool:
        """True when the reply that is drafted next must be held for the Owner. Never raises (a refused token excepted: the worker must see it)."""
        try:
            text, lead_raw = str(item.get("text") or ""), item.get("lead_id")
            kind = request_kind(text)
            if kind is None or lead_raw is None:
                return False
            tenant, lead = uuid.UUID(str(item["tenant_id"])), uuid.UUID(str(lead_raw))
            source = sources or WorkerSources(self._repo, token)
            settings = source.settings(tenant)   # unreadable settings: the usual reply and NO log row (nothing is known: "not connected" would be false)
            facts = facts_for(_Known(source, settings), tenant, lead, kind, text, employee_may_send_media=employee_may_send_media)
            decision = decide(facts)
            outcome, reason = decision.outcome, decision.reason
            if outcome in ("sent", "queued", "waiting_for_window"):
                outcome, reason = "not_sent", "nothing_to_send"   # nothing can be sent yet: say so, never "sent"
            self._log(token, tenant, lead, kind, outcome, reason)
            return outcome == "asked_you"
        except TokenRejected:
            raise
        except Exception as exc:  # noqa: BLE001 - a failing step never changes the reply
            logger.warning("send_on_request: left the reply as it was (%s)", exc.__class__.__name__)
            return False

    def _log(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, kind: str, outcome: str, reason: str | None) -> None:
        try:
            self._repo.worker_log(token, tenant, lead, kind, [], outcome, reason)
        except TokenRejected:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("send_on_request: a log row was not written (%s)", exc.__class__.__name__)
