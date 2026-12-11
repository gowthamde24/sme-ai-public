"""Meta's WhatsApp Cloud API behind the provider interface (app/whatsapp/channel.py): a wrapper around the code that was already here, with NO change of behaviour.

  webhook   X-Hub-Signature-256 over the raw body, checked with OUR app secret, or (every account the body names listed) with the business's OWN app secret: `webhook.signature_ok` and
            `webhook.signature_ok_for_accounts`, unchanged; the reading is `webhook.parse`, unchanged
  sending   the payload builders of `adapter.py` and `GraphClient.post_message`, unchanged
  templates `GraphClient.list_templates`; access `GraphClient.phone_details`

An adapter made only to receive (the existing route `POST /v1/webhooks/whatsapp`) needs no credentials; one made to send is given the graph client, the token and the ids."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

from app.outbox.adapter import SendResult
from app.whatsapp import webhook
from app.whatsapp.adapter import failure_of, template_payload, text_payload
from app.whatsapp.channel import Access, Identity, TemplateInfo, WebhookRefused, lowered
from app.whatsapp.graph import GraphClient
from app.whatsapp.webhook import Event


def _plus(to: str) -> str:
    return "+" + re.sub(r"\D", "", to)


class MetaCloudAdapter:
    provider = "meta"

    def __init__(
        self,
        *,
        app_secret: str | None = None,
        app_secrets: Mapping[str, str] | None = None,
        graph: GraphClient | None = None,
        token: str | None = None,
        waba_id: str | None = None,
        phone_number_id: str | None = None,
        display_number: str | None = None,
    ) -> None:
        self._app_secret = app_secret
        self._app_secrets: Mapping[str, str] = app_secrets or {}
        self._graph, self._token = graph, token
        self._waba, self._number, self._display = waba_id, phone_number_id, display_number

    def __repr__(self) -> str:
        return "MetaCloudAdapter(<hidden>)"

    def identity(self) -> Identity:
        return Identity("meta", self._waba, self._number, self._display)

    # ------------------------------------------------------------------ receiving
    def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> list[Event]:
        if len(body) > webhook.MAX_BODY_BYTES:
            raise WebhookRefused("too_large")
        signed = lowered(headers).get("x-hub-signature-256")
        # ours first; a business's OWN app (its secret listed for its account in WHATSAPP_APP_SECRETS) only when every account the body names is listed
        if not (webhook.signature_ok(body, signed, self._app_secret) or webhook.signature_ok_for_accounts(body, signed, self._app_secrets)):
            raise WebhookRefused("bad_signature")
        try:
            payload = json.loads(body)
        except ValueError:
            raise WebhookRefused("bad_body") from None
        return self.parse(payload)

    def parse(self, payload: Any) -> list[Event]:
        return webhook.parse(payload)

    # ------------------------------------------------------------------ sending
    def _ready(self) -> bool:
        return self._graph is not None and bool(self._token) and bool(self._number)

    def send_text(self, to: str, text: str, *, callback: str | None = None) -> SendResult:
        if not self._ready() or self._graph is None or self._token is None or self._number is None:
            return SendResult(False, None, "not_configured")
        payload = text_payload(_plus(to), text, callback or "")
        if callback is None:
            payload.pop("biz_opaque_callback_data")
        result = self._graph.post_message(self._number, self._token, payload)
        return SendResult(True, result.wamid) if result.ok and result.wamid else failure_of(result)

    def send_template(self, to: str, name: str, language: str, variables: list[str], *, callback: str | None = None, opt_out: bool = False) -> SendResult:
        if not self._ready() or self._graph is None or self._token is None or self._number is None:
            return SendResult(False, None, "not_configured")
        payload = template_payload(_plus(to), name, language, variables, callback or "", opt_out=opt_out)
        if callback is None:
            payload.pop("biz_opaque_callback_data")
        result = self._graph.post_message(self._number, self._token, payload)
        return SendResult(True, result.wamid) if result.ok and result.wamid else failure_of(result)

    # ------------------------------------------------------------------ templates and access
    def list_templates(self) -> list[TemplateInfo] | None:
        if self._graph is None or not self._token or not self._waba:
            return None
        got = self._graph.list_templates(self._waba, self._token)
        if got is None:
            return None
        return [TemplateInfo(t["name"], t["language"], t["status"], t["rejected_reason"] if isinstance(t.get("rejected_reason"), str) else None) for t in got]

    def check_access(self) -> Access:
        if not self._ready() or self._graph is None or self._token is None or self._number is None:
            return Access(False, "not_configured")
        result = self._graph.phone_details(self._number, self._token)
        if result.ok:
            return Access(True, None, self._waba)
        if result.status in (401, 403) or result.error_code in (190, 10):
            return Access(False, "credentials_rejected")
        return Access(False, "rate_limited" if result.status == 429 else "unavailable")
