"""Sending through a provider connection (docs/contracts/wa-providers.md, section 5). The outbox's channel adapter named `whatsapp` is this router: a message whose send context is Meta's own (`provider == "meta"`
and a token reference that is not `conn:<id>`) goes to the existing `WhatsAppCloudAdapter` UNCHANGED; a message of a provider connection goes through the registry's adapter for that provider.

Everything that decides WHETHER a message may leave has already run before this: consent, opt-out, the do-not-contact list, quiet hours, the sending kill switch, the 24-hour window (the database says
`window_open` and names the approved template) and the owner's approval. The router only chooses HOW, with the same rules as Meta's adapter:
  * the test allow-list (WHATSAPP_ALLOWED_RECIPIENTS) applies first, to every provider
  * window open  -> a text; window closed -> the approved template the database named (its values, never the message text, unless the template is an older single-variable one); none -> `template_required`
  * photos are not carried through a provider connection yet: a message with photos is `rejected`, never sent without them; a voice note is left out (best effort, as for Meta) and the text goes
  * the provider must be registered (its switch on): an unknown or switched-off provider is `not_configured` (never replaced by another provider, never by Meta's door)
  * the key is read from the message's OWN workspace's secret (`sme-ws-<workspace>-conn-...`) by the adapter; a workspace without one sends nothing
Every failure is a closed outbox word; nothing here logs a number, a text, a key or an id."""

from __future__ import annotations

import logging
import re
import uuid
from typing import Any

from app.outbox.adapter import OutgoingMessage, SendContext, SendResult
from app.whatsapp.adapter import WhatsAppCloudAdapter, template_param
from app.whatsapp.channel import Connection
from app.whatsapp.registry import ProviderOff, ProviderRegistry

logger = logging.getLogger("app.whatsapp.provider_send")

CONN_PREFIX = "conn:"
_CONN = re.compile(r"conn:([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")


def is_connection(ctx: SendContext) -> bool:
    return ctx.provider != "meta" or ctx.token_ref.startswith(CONN_PREFIX)


class ProviderRouter:
    name = "whatsapp"

    def __init__(self, meta: WhatsAppCloudAdapter, registry: ProviderRegistry, allowed: frozenset[str] | None = None) -> None:
        self._meta, self._registry, self._allowed = meta, registry, allowed

    def __getattr__(self, attr: str) -> Any:   # may_reach_last4 and anything else the outbox asks of Meta's adapter
        return getattr(self._meta, attr)

    def send(self, message: OutgoingMessage) -> SendResult:
        ctx = message.wa
        if ctx is None or not is_connection(ctx):
            return self._meta.send(message)
        return self._through_connection(message, ctx)

    def _through_connection(self, message: OutgoingMessage, ctx: SendContext) -> SendResult:
        found = _CONN.fullmatch(ctx.token_ref)
        if found is None or message.tenant_id is None:
            return SendResult(False, None, "not_configured")
        digits = "".join(ch for ch in message.to_phone if ch.isdigit())
        if self._allowed is not None and digits not in self._allowed:
            logger.warning("whatsapp: a message to a number outside the test allow-list was not sent")
            return SendResult(False, None, "rejected")
        # the workspace is the message's own (the claim's), never anything read from the context: the adapter reads THAT workspace's key
        connection = Connection(uuid.UUID(found.group(1)), message.tenant_id, ctx.provider, "", ctx.phone_number_id)
        try:
            channel = self._registry.for_connection(connection)
        except ProviderOff:
            logger.warning("whatsapp: a provider connection's message was not sent: its provider is off")
            return SendResult(False, None, "not_configured")
        to = "+" + digits
        if ctx.window_open:
            if message.media:
                logger.warning("whatsapp: photos are not carried through a provider connection yet")
                return SendResult(False, None, "rejected")
            return channel.send_text(to, message.body)   # the voice note is left out: a text always goes alone here
        if message.media:
            return SendResult(False, None, "window_closed")
        if ctx.template is None:
            return SendResult(False, None, "template_required")
        values = [template_param(v) for v in ctx.template.variables] if ctx.template.variables else [template_param(message.body)]
        if not values or any(v is None for v in values):
            return SendResult(False, None, "rejected")
        return channel.send_template(to, ctx.template.name, ctx.template.language, [v for v in values if v is not None], opt_out=ctx.template.opt_out)
