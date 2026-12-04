"""Interakt (docs/contracts/wa-provider-connectors.md; official pages read 1 Dec 2026).

Send: POST https://api.interakt.ai/v1/public/message/ with `Authorization: Basic <api key>` and `{countryCode, phoneNumber, callbackData, type: "Template", template: {name, languageCode, bodyValues}}`; the answer is
`{result, message, id}` and carries NO delivery status (that comes by webhook). Public APIs are not on the Starter plan; limits are 300 (Growth) and 600 (Advanced) requests a minute, over which Interakt answers 429.
Webhooks: header `Interakt-Signature: sha256=<hex HMAC-SHA256 of the raw body with the secret>`; types message_api_sent|delivered|read|failed|clicked, message_received (Advanced plan), message_template_status_update.
Templates only: the pages read show no free-text send in the public API."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from typing import Any

from app.outbound_http import GuardedHttp, HttpResult
from app.wa_providers.errors import ProviderError

SEND_URL = "https://api.interakt.ai/v1/public/message/"
HOST = "api.interakt.ai"
_PHONE = re.compile(r"^\+([1-9][0-9]{7,14})$")
_NAME = re.compile(r"^[a-z0-9_]{1,512}$")
_LANG = re.compile(r"^[a-z]{2}(_[A-Z]{2})?$")
MAX_VARIABLES = 10
MAX_VALUE = 1024


def _check(result: HttpResult) -> None:
    code = result.status
    if code in (401, 403):
        raise ProviderError("credentials_rejected")
    if code == 429:
        raise ProviderError("rate_limited", retry_after_s=result.retry_after_s)
    if code in (400, 404, 422):
        raise ProviderError("invalid_request")
    if not result.ok:
        raise ProviderError("unavailable", retry_after_s=result.retry_after_s)


class InteraktClient:
    def __init__(self, api_key: str, http: GuardedHttp | None = None) -> None:
        if not api_key or len(api_key) > 400 or any(c in api_key for c in "\r\n "):
            raise ProviderError("credentials_rejected")
        self._key, self._http = api_key, http or GuardedHttp()

    def __repr__(self) -> str:
        return "InteraktClient(key=<hidden>)"

    def send_template(self, phone_e164: str, template: str, language: str, body_values: list[str], callback_data: str) -> str:
        """Hand one approved template to Interakt. Answers Interakt's message id. Never raises anything but ProviderError."""
        m = _PHONE.match(phone_e164)
        if m is None or not _NAME.match(template) or not _LANG.match(language) or len(body_values) > MAX_VARIABLES or any(len(v) > MAX_VALUE or "\n\n\n" in v for v in body_values) or len(callback_data) > 200:
            raise ProviderError("invalid_request")
        digits = m.group(1)
        # India (+91) is the only market built: 10 digits after the code; other codes go as `fullPhoneNumber`
        body: dict[str, Any] = {"fullPhoneNumber": digits, "callbackData": callback_data, "type": "Template", "template": {"name": template, "languageCode": language, "bodyValues": body_values}}
        result = self._http.request("POST", SEND_URL, headers={"Authorization": f"Basic {self._key}"}, json_body=body, allowed_host=lambda h: h == HOST)
        _check(result)
        data = result.data if isinstance(result.data, dict) else {}
        if data.get("result") is not True or not isinstance(data.get("id"), str):
            raise ProviderError("invalid_request" if data.get("result") is False else "unavailable")
        return str(data["id"])


# ---- the webhook ----------------------------------------------------------------------------------------------------------------------------------


class SignatureRejected(Exception):
    """Not from Interakt (or no secret set). No detail on purpose."""


def verify_signature(headers: dict[str, str], raw: bytes, secret: str) -> None:
    got = headers.get("interakt-signature", "")
    if not secret or not got.startswith("sha256="):
        raise SignatureRejected
    expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(got, expected):
        raise SignatureRejected


@dataclass(frozen=True)
class Event:
    kind: str                 # incoming | sent | delivered | read | failed | clicked | template_status
    message_id: str           # Interakt's message id (the idempotency key of an event)
    phone: str | None = None  # digits with the country code, from data.customer.channel_phone_number
    text: str | None = None   # an incoming message's text (never logged)
    callback_data: str | None = None   # what we sent as callbackData (our own message id) on a status event
    failure_code: str | None = None
    opted_in: bool | None = None   # the shop's `whatsapp_opted_in` trait: a HINT only, never consent


_STATUS = {"message_api_sent": "sent", "message_api_delivered": "delivered", "message_api_read": "read", "message_api_failed": "failed", "message_api_clicked": "clicked"}


def _d(x: Any) -> dict[str, Any]:
    return x if isinstance(x, dict) else {}


def parse_event(raw: bytes) -> Event | None:
    """The one event in a verified body, or None for a type we do not use. Never raises on odd shapes."""
    try:
        body = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(body, dict):
        return None
    t, data = body.get("type"), _d(body.get("data"))
    customer, message = _d(data.get("customer")), _d(data.get("message"))
    if t == "message_template_status_update":
        return Event("template_status", str(data.get("message_template_id") or "")[:100] or "unknown")
    kind = "incoming" if t == "message_received" else _STATUS.get(str(t))
    mid = message.get("id")
    if kind is None or not isinstance(mid, str) or not mid:
        return None
    traits = _d(customer.get("traits"))
    phone = customer.get("channel_phone_number")
    cb = _d(_d(message.get("meta_data")).get("source_data")).get("callback_data")
    code = message.get("channel_error_code")
    optin = traits.get("whatsapp_opted_in")
    text = message.get("message") if kind == "incoming" and isinstance(message.get("message"), str) else None
    return Event(
        kind,
        mid[:100],
        phone if isinstance(phone, str) and re.fullmatch(r"[0-9]{8,15}", phone) else None,
        text[:4000] if text else None,
        cb[:200] if isinstance(cb, str) else None,
        str(code)[:20] if code is not None and kind == "failed" else None,
        optin if isinstance(optin, bool) else None,
    )
