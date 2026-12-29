"""The WhatsApp Cloud API channel adapter (job BR, ADR 0076), behind the outbox's ChannelAdapter port.

What it does with one claimed message (the database has already decided that it may go: policy, blocks, quiet hours, kill switches):
  * no active number for the business, or no token for it           -> failed `not_configured`
  * the number is not on the test allow-list (WHATSAPP_ALLOWED_RECIPIENTS, set on staging)     -> failed `rejected`, nothing leaves
  * the customer's 24-hour window is OPEN                           -> photos first (each an `image` message from its signed URL; the text is the first photo's caption when it fits 1,024
                                                                       characters), else one `text` message
  * the window is CLOSED (Meta allows only an approved template)    -> the approved template the database named (its variables are the values the database filled: {{1}} first name, {{2}} business name; never the message text); no template -> failed
                                                                       `template_required`; a message with photos -> failed `window_closed` (photos cannot go in a template)
  * Meta refuses: 131047 (outside the window) -> `window_closed`; 131026 (cannot be delivered to that number) -> `recipient_unreachable`; 131042 (no payment method at Meta) -> `payment_needed`; 190 / 401 (token) -> `not_configured`;
                  429, 5xx, 130429 / 131056 / 80007 (rate / pair rate / throughput) or the network -> transient (offered again, up to MAX_SEND_ATTEMPTS); any other 4xx -> `rejected`

IDEMPOTENCY. Meta documents no idempotency key for sends. The message id travels as `biz_opaque_callback_data` (and "<id>:<n>" for a photo); the delivery webhook returns it, and the database then
records a message whose own answer was lost as SENT with the WhatsApp id (public.wa_ingest_status), so its lapsed claim is not sent twice. Between the send and that webhook (normally seconds) a
crash can still repeat a message; this is the residual risk ADR 0076 states.

The phone number, the text and the token are never logged."""

from __future__ import annotations

import logging
import re
from typing import Any

from app.outbox.adapter import OutgoingMessage, SendResult
from app.whatsapp.first_templates import OPT_OUT_PAYLOAD
from app.whatsapp.graph import GraphClient, GraphResult
from app.whatsapp.tokens import TokenResolver

logger = logging.getLogger("app.whatsapp.adapter")

# what WhatsApp accepts as audio (a WAV is not among them): a provider's note in any other form is left out and the text goes alone (ADR 0088)
AUDIO_TYPES = {"audio/ogg; codecs=opus", "audio/ogg", "audio/mpeg", "audio/aac", "audio/mp4", "audio/amr"}   # Meta: OGG only with the Opus codec and mono; our converter makes exactly that
CAPTION_MAX = 1024  # Meta: image caption
TEMPLATE_PARAM_MAX = 1000
_SPACES = re.compile(r"\s+")
_RATE_CODES = {130429, 131056, 80007, 131048}
_UNREACHABLE_CODES = {131026}
_TOKEN_CODES = {190, 10}
_PAYMENT_CODE = 131042   # no payment method at Meta: it delivers nothing that costs, a first message or a reply past the month's free ones


def allow_list(raw: str | None) -> frozenset[str] | None:
    """WHATSAPP_ALLOWED_RECIPIENTS (separated by ; or ,) as a set of digit strings; None (unset) means no fence, an empty string means a fence that lets nothing through."""
    if raw is None:
        return None
    return frozenset(d for d in ("".join(ch for ch in part if ch.isdigit()) for part in re.split(r"[;,]", raw)) if d)


def template_param(text: str) -> str | None:
    """The one variable of a template: Meta does not accept new lines, tabs or runs of spaces in a template parameter. None when the text does not fit."""
    one = _SPACES.sub(" ", text).strip()
    return one if one and len(one) <= TEMPLATE_PARAM_MAX else None


def text_payload(to: str, body: str, callback: str) -> dict[str, Any]:
    return {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to, "type": "text", "text": {"preview_url": False, "body": body}, "biz_opaque_callback_data": callback}


def image_payload(to: str, link: str, caption: str | None, callback: str) -> dict[str, Any]:
    image: dict[str, Any] = {"link": link}
    if caption:
        image["caption"] = caption
    return {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to, "type": "image", "image": image, "biz_opaque_callback_data": callback}


def audio_payload(to: str, media_id: str, callback: str) -> dict[str, Any]:
    return {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to, "type": "audio", "audio": {"id": media_id}, "biz_opaque_callback_data": callback}


def template_payload(to: str, name: str, language: str, variables: list[str], callback: str, *, opt_out: bool = False) -> dict[str, Any]:
    components: list[dict[str, Any]] = [{"type": "body", "parameters": [{"type": "text", "text": v} for v in variables]}]
    if opt_out:   # a marketing template's quick-reply button (index 0): its payload comes back in the webhook when the customer taps it
        components.append({"type": "button", "sub_type": "quick_reply", "index": "0", "parameters": [{"type": "payload", "payload": OPT_OUT_PAYLOAD}]})
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "template",
        "template": {"name": name, "language": {"code": language}, "components": components},
        "biz_opaque_callback_data": callback,
    }


def failure_of(result: GraphResult) -> SendResult:
    """Meta's refusal as the outbox's closed failure code, and whether it is worth another try."""
    code = result.error_code
    if code == 131047:
        return SendResult(False, None, "window_closed")
    if code == _PAYMENT_CODE:
        return SendResult(False, None, "payment_needed")
    if code in _UNREACHABLE_CODES:
        return SendResult(False, None, "recipient_unreachable")
    if code in _TOKEN_CODES or result.status in (401, 403):
        return SendResult(False, None, "not_configured")
    if code in _RATE_CODES or result.status == 429:
        return SendResult(False, None, "rate_limited", retry=True)
    if result.transient or result.status == 0:
        return SendResult(False, None, "timeout" if result.status == 0 else "adapter_error", retry=True)
    return SendResult(False, None, "rejected")


class WhatsAppCloudAdapter:
    name = "whatsapp"

    def __init__(self, graph: GraphClient, tokens: TokenResolver, allowed: frozenset[str] | None = None) -> None:
        self._graph = graph
        self._tokens = tokens
        self._allowed = allowed   # None: no fence. A set (maybe empty): the only numbers (digits) a message may go to

    def may_reach_last4(self, last4: str) -> bool:
        """Could a number ending in these four digits be reached? False only when the test fence is on and no allowed number ends so (a number that does end so may still be refused at the send)."""
        return self._allowed is None or any(n.endswith(last4) for n in self._allowed)

    def send(self, message: OutgoingMessage) -> SendResult:
        ctx = message.wa
        if ctx is None:
            return SendResult(False, None, "not_configured")
        token = self._tokens.get(ctx.token_ref)
        if token is None:
            logger.error("whatsapp: no token for a business's token reference")
            return SendResult(False, None, "not_configured")
        digits = "".join(ch for ch in message.to_phone if ch.isdigit())
        if self._allowed is not None and digits not in self._allowed:
            logger.warning("whatsapp: a message to a number outside the test allow-list was not sent")
            return SendResult(False, None, "rejected")
        to = "+" + digits
        callback = str(message.message_id)
        if ctx.window_open:
            return self._within_window(message, ctx.phone_number_id, token, to, callback)
        if message.media:
            return SendResult(False, None, "window_closed")
        if ctx.template is None:
            return SendResult(False, None, "template_required")
        # its variables are the values the database filled (first name, business name), never the message text (owner, 15 Nov 2026; since migration 20261231998887 also when the template has only {{1}})
        if not ctx.template.variables:
            return SendResult(False, None, "template_required")
        values = [template_param(v) for v in ctx.template.variables]
        if any(v is None for v in values):
            return SendResult(False, None, "rejected")
        result = self._graph.post_message(ctx.phone_number_id, token, template_payload(to, ctx.template.name, ctx.template.language, [v for v in values if v is not None], callback, opt_out=ctx.template.opt_out))
        return SendResult(True, result.wamid) if result.ok and result.wamid else failure_of(result)

    def _within_window(self, message: OutgoingMessage, phone_number_id: str, token: str, to: str, callback: str) -> SendResult:
        first: str | None = None
        text_sent = False
        for position, ref in enumerate(message.media, start=1):
            if ref.url is None:
                return SendResult(False, None, "adapter_error", retry=True)
            caption = message.body if position == 1 and len(message.body) <= CAPTION_MAX else None
            result = self._graph.post_message(phone_number_id, token, image_payload(to, ref.url, caption, message.media_key(position)))
            if not result.ok or not result.wamid:
                return failure_of(result)
            first = first or result.wamid
            text_sent = text_sent or caption is not None
        if not text_sent:
            result = self._graph.post_message(phone_number_id, token, text_payload(to, message.body, callback))
            if not result.ok or not result.wamid:
                return failure_of(result)
            first = first or result.wamid
        self._voice_note(message, phone_number_id, token, to)
        return SendResult(True, first)

    def _voice_note(self, message: OutgoingMessage, phone_number_id: str, token: str, to: str) -> None:
        """The spoken copy, AFTER the text has gone (job CV): only inside the 24-hour window, only in a form WhatsApp accepts, and best effort: a refusal is logged by its code and never changes the outcome of the message."""
        clip = message.audio
        if clip is None or clip.content_type not in AUDIO_TYPES:
            return
        uploaded = self._graph.upload_media(phone_number_id, token, clip.audio, clip.content_type)
        media_id = uploaded.body.get("id") if uploaded.ok else None
        if not isinstance(media_id, str) or not media_id:
            logger.warning("whatsapp: a voice note could not be uploaded (http=%s)", uploaded.status)
            return
        sent = self._graph.post_message(phone_number_id, token, audio_payload(to, media_id, message.audio_key))
        if not sent.ok:
            logger.warning("whatsapp: a voice note was refused (http=%s)", sent.status)
