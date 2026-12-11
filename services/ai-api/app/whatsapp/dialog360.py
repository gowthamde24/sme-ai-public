"""360dialog (Cloud API hub) behind the provider interface (app/whatsapp/channel.py). 360dialog speaks Meta's own message format, so the parser (`webhook.parse`) and the payload builders (`adapter.text_payload`,
`adapter.template_payload`) are the Meta ones; what is new is the door (address, key header), the way the sender is authenticated and the account cross-check.

FACTS READ FROM 360DIALOG'S OWN PUBLIC DOCUMENTATION (docs.360dialog.com, read 9 Dec 2026)  [verified]
  * send:        POST https://waba-v2.360dialog.io/messages, header `D360-API-KEY: <key>`, Meta's JSON (`messaging_product`, `to`, `type: text|template`, ...); the recipient is "country code plus digits, no plus sign"
  * webhook:     the payload is Meta's (`object: whatsapp_business_account`, `entry[].id`, `changes[].value.metadata.{display_phone_number, phone_number_id}`, `messages[]`, `statuses[]`)
  * webhook URL: set per phone number or per WABA, in their hub or by `POST /v1/configs/webhook` {url, headers}; `headers` are "custom headers sent with webhook notifications (e.g. Authorization)";
                 their page "Set Webhook URL with Basic Auth" shows `Authorization: Basic base64(USER:PASS)`. Delivery needs HTTP 200 within 5 seconds; a failure is retried (their page says up to 7 days).
  * account:     `GET /waba_webhook` answers {url, headers, waba_id (integer), numbers_on_this_waba}
  * templates:   `GET /message_templates` (the older `/v1/configs/templates` is deprecated), query `fields`, `limit`, `after`/`before` cursors, answer {data: [...], paging}
  * NO webhook SIGNATURE is documented (no HMAC header): the sender is authenticated by the Basic-auth header we ask them to send, which carries the connection id and the per-connection secret.
NOT VERIFIED (a test account is needed; each is marked [unverified] where it is used)
  * that `entry[].id` is the same WABA id that `GET /waba_webhook` returns (the cross-check below refuses a body when it is not)
  * that the answer of a send is {messages: [{id}]} as Meta's is (the sender treats an answer without an id as failed, never as sent)
  * that `biz_opaque_callback_data` is accepted on a send (so it is NOT sent: our own claim is the idempotency here, see ADR 0076)
  * the provider's error body (our guarded client gives only the status), their terms on AI assistants, whether a group message can reach a one-to-one number
Nothing here logs a phone number, a message text, a key or a secret."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import re
import secrets
from collections.abc import Callable, Mapping
from typing import Any

from app.outbound_http import GuardedHttp, HttpResult
from app.outbox.adapter import SendResult
from app.whatsapp import webhook
from app.whatsapp.adapter import template_payload, text_payload
from app.whatsapp.channel import Access, Connection, Identity, TemplateInfo, WebhookRefused, lowered
from app.whatsapp.webhook import Event

BASE = "https://waba-v2.360dialog.io"
HOST = "waba-v2.360dialog.io"
KEY_KIND = "wa_360dialog"   # the workspace-prefixed secret `sme-ws-<workspace>-conn-wa-360dialog` (app/connector_vault.py) holds {"api_key": ...}
MAX_PAGES = 10


def new_secret() -> str:
    """The per-connection secret: 256 random bits, URL-safe. Shown to nobody: it goes to 360dialog's webhook settings and its hash into the database."""
    return secrets.token_urlsafe(32)


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def basic_header(connection_id: object, secret: str) -> str:
    """`Authorization: Basic base64(<connection id>:<secret>)`, the value we ask 360dialog to send with every webhook of this connection."""
    return "Basic " + base64.b64encode(f"{connection_id}:{secret}".encode()).decode()


def _status_failure(result: HttpResult) -> SendResult:
    code = result.status
    if code in (401, 403) or result.error in ("blocked", "host"):
        return SendResult(False, None, "not_configured")
    if code == 429:
        return SendResult(False, None, "rate_limited", retry=True)
    if code is None:
        return SendResult(False, None, "timeout" if result.error == "timeout" else "adapter_error", retry=result.error in ("timeout", "refused", "dns", "tls"))
    if code >= 500:
        return SendResult(False, None, "adapter_error", retry=True)
    return SendResult(False, None, "rejected")


def _digits(to: str) -> str:
    return re.sub(r"\D", "", to)


class Dialog360Adapter:
    provider = "360dialog"

    def __init__(self, connection: Connection, *, api_key: Callable[[], str | None] | None = None, http: GuardedHttp | None = None) -> None:
        self._c = connection
        self._key = api_key   # read lazily from the workspace secrets store: a receive-only adapter never touches it
        self._http = http or GuardedHttp()

    def __repr__(self) -> str:
        return "Dialog360Adapter(<hidden>)"

    def identity(self) -> Identity:
        return Identity("360dialog", self._c.waba_id, self._c.phone_number_id, self._c.display_phone)

    # ------------------------------------------------------------------ receiving
    def _sender_ok(self, authorization: str | None) -> bool:
        if not authorization or not authorization[:6].lower() == "basic " or not self._c.secret_hash:
            return False
        try:
            raw = base64.b64decode(authorization[6:].strip(), validate=True).decode()
        except (binascii.Error, ValueError):
            return False
        user, _, password = raw.partition(":")
        user_ok = hmac.compare_digest(user.encode(), str(self._c.connection_id).encode())
        pass_ok = hmac.compare_digest(hash_secret(password).encode(), self._c.secret_hash.encode())
        return user_ok and pass_ok

    def _cross_check(self, payload: Any) -> None:
        """The body's own account is only CHECKED against the connection, never believed: every account id (`entry[].id`) and every number id (`metadata.phone_number_id`) it names must be this connection's, and a change that
        carries messages or statuses must name its number. [unverified: that `entry[].id` is the WABA id `GET /waba_webhook` returns]"""
        if not isinstance(payload, dict) or payload.get("object") != "whatsapp_business_account" or not isinstance(payload.get("entry"), list) or not payload["entry"]:
            raise WebhookRefused("bad_body")
        for entry in payload["entry"]:
            if not isinstance(entry, dict) or entry.get("id") != self._c.waba_id:
                raise WebhookRefused("wrong_account")
            for change in entry.get("changes") or []:
                value = change.get("value") if isinstance(change, dict) else None
                if not isinstance(value, dict):
                    continue
                metadata = value.get("metadata")
                number = metadata.get("phone_number_id") if isinstance(metadata, dict) else None
                carries = bool(value.get("messages") or value.get("statuses"))
                if (carries or number is not None) and number != self._c.phone_number_id:
                    raise WebhookRefused("wrong_account")

    def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> list[Event]:
        if len(body) > webhook.MAX_BODY_BYTES:
            raise WebhookRefused("too_large")
        if not self._sender_ok(lowered(headers).get("authorization")):
            raise WebhookRefused("bad_secret")
        try:
            payload = json.loads(body)
        except ValueError:
            raise WebhookRefused("bad_body") from None
        self._cross_check(payload)
        return self.parse(payload)

    def parse(self, payload: Any) -> list[Event]:
        """Meta's reader, after a one-to-one number's body is stripped of anything that names a group (a group message is not an enquiry from one customer). [unverified: whether a group message can reach such a number]"""
        if not isinstance(payload, dict):
            return []
        entries: list[Any] = []
        for entry in payload.get("entry") or []:
            if not isinstance(entry, dict):
                continue
            changes: list[Any] = []
            for change in entry.get("changes") or []:
                value = change.get("value") if isinstance(change, dict) else None
                if isinstance(value, dict):
                    kept = {
                        **value,
                        "messages": [m for m in value.get("messages") or [] if isinstance(m, dict) and "group_id" not in m],
                        "statuses": [s for s in value.get("statuses") or [] if isinstance(s, dict) and s.get("recipient_type") != "group"],
                    }
                    change = {**change, "value": kept}
                changes.append(change)
            entries.append({**entry, "changes": changes})
        return webhook.parse({**payload, "entry": entries})

    # ------------------------------------------------------------------ the guarded calls
    def _key_value(self) -> str | None:
        key = self._key() if self._key is not None else None
        return key if key and len(key) <= 400 and not any(c in key for c in "\r\n ") else None

    def _call(self, method: str, path: str, *, json_body: Any = None) -> HttpResult | None:
        key = self._key_value()
        if key is None:
            return None
        return self._http.request(method, BASE + path, headers={"D360-API-KEY": key}, json_body=json_body, allowed_host=lambda h: h == HOST)

    def _send(self, payload: dict[str, Any]) -> SendResult:
        payload.pop("biz_opaque_callback_data", None)   # [unverified: accepted by 360dialog] not sent
        result = self._call("POST", "/messages", json_body=payload)
        if result is None:
            return SendResult(False, None, "not_configured")
        if not result.ok:
            return _status_failure(result)
        messages = result.data.get("messages") if isinstance(result.data, dict) else None
        wamid = messages[0].get("id") if isinstance(messages, list) and messages and isinstance(messages[0], dict) else None   # [unverified: the answer has Meta's shape]
        return SendResult(True, wamid) if isinstance(wamid, str) and wamid else SendResult(False, None, "adapter_error")

    def send_text(self, to: str, text: str, *, callback: str | None = None) -> SendResult:
        return self._send(text_payload(_digits(to), text, ""))

    def send_template(self, to: str, name: str, language: str, variables: list[str], *, callback: str | None = None, opt_out: bool = False) -> SendResult:
        return self._send(template_payload(_digits(to), name, language, variables, "", opt_out=opt_out))

    def list_templates(self) -> list[TemplateInfo] | None:
        out: list[TemplateInfo] = []
        path: str | None = "/message_templates?fields=name,language,status,rejected_reason&limit=100"
        for _ in range(MAX_PAGES):
            if path is None:
                break
            result = self._call("GET", path)
            if result is None or not result.ok or not isinstance(result.data, dict):
                return None
            for item in result.data.get("data") or []:
                if isinstance(item, dict) and isinstance(item.get("name"), str) and isinstance(item.get("language"), str) and isinstance(item.get("status"), str):
                    reason = item.get("rejected_reason")
                    out.append(TemplateInfo(item["name"], item["language"], item["status"], reason if isinstance(reason, str) else None))
            paging = result.data.get("paging")
            nxt = paging.get("next") if isinstance(paging, dict) else None   # [unverified: the paging shape]
            path = nxt[len(BASE):] if isinstance(nxt, str) and nxt.startswith(BASE + "/") else None
        return out

    def check_access(self) -> Access:
        """`GET /waba_webhook` needs the key and names the account the key belongs to: no message is sent and nothing is changed."""
        result = self._call("GET", "/waba_webhook")
        if result is None:
            return Access(False, "not_configured")
        if result.ok and isinstance(result.data, dict):
            waba = result.data.get("waba_id")
            held = result.data.get("numbers_on_this_waba")   # [unverified: whether these are phone number ids or display numbers; the connect step refuses unless the typed id is in the list]
            numbers = tuple(str(n) for n in held if isinstance(n, (str, int)) and not isinstance(n, bool)) if isinstance(held, list) else None
            return Access(True, None, str(waba) if isinstance(waba, (int, str)) and not isinstance(waba, bool) else None, numbers)
        if result.status in (401, 403):
            return Access(False, "credentials_rejected")
        return Access(False, "rate_limited" if result.status == 429 else "unavailable")

    def register_webhook(self, url: str, authorization: str) -> bool:
        """Ask 360dialog to post this connection's events to `url` with the given Authorization header (`POST /v1/configs/webhook`; they answer that the change is applied within seconds)."""
        result = self._call("POST", "/v1/configs/webhook", json_body={"url": url, "headers": {"Authorization": authorization}})
        return result is not None and result.ok
