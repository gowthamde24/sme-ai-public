"""A stand-in for Meta's Graph API, for tests and for local runs (job BR). Same paths, same payload rules and the same refusals as the documented API, WITHOUT a network, an account or a cost:

  POST /{version}/{phone_number_id}/messages        text / image / template, bearer token required; a text or an image outside the customer's 24-hour window is refused with code 131047 (as
                                                    Meta does); a template that was not registered as approved is refused with 132001; every ATTEMPT is kept, because Meta does not
                                                    deduplicate (there is no idempotency key), so a test can see a repeated send
  POST /{version}/{phone_number_id}/register        switches a number on with a six-digit PIN; a number that has another PIN is refused with 133005
  POST /{version}/{phone_number_id}/smb_app_data    coexistence: the phone's contacts, then its chats; answers a request id; each kind once per number, a second time is refused (Meta documents "once", not the code)
  POST /{version}/{waba_id}/message_templates       a template for review: answers {id, status: "PENDING", category}

`fail(to, status, code)` queues a refusal for the next send to that number (a test's way to make "Meta" misbehave). `transport()` is an httpx transport for an in-process client; the server script
`scripts/fake_whatsapp_server.py` puts the same object behind a local HTTP port. It is test code: it validates what a real call would be rejected for, not everything Meta checks."""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

_MESSAGES = re.compile(r"^/(?P<version>v[0-9.]+)/(?P<id>[0-9]+)/messages$")
_MEDIA = re.compile(r"^/(?P<version>v[0-9.]+)/(?P<id>[0-9]+)/media$")
_PHONE = re.compile(r"^/(?P<version>v[0-9.]+)/(?P<id>[0-9]+)$")
_SUBSCRIBED = re.compile(r"^/(?P<version>v[0-9.]+)/(?P<id>[0-9]+)/subscribed_apps$")
_APP_DATA = re.compile(r"^/(?P<version>v[0-9.]+)/(?P<id>[0-9]+)/smb_app_data$")
_REGISTER = re.compile(r"^/(?P<version>v[0-9.]+)/(?P<id>[0-9]+)/register$")
_OAUTH = re.compile(r"^/(?P<version>v[0-9.]+)/oauth/access_token$")
_TEMPLATES = re.compile(r"^/(?P<version>v[0-9.]+)/(?P<id>[0-9]+)/message_templates$")


def _error(status: int, code: int, message: str) -> tuple[int, dict[str, Any]]:
    return status, {"error": {"message": message, "type": "OAuthException", "code": code, "error_data": {"messaging_product": "whatsapp", "details": message}, "fbtrace_id": "FAKE"}}


class FakeGraph:
    meta_has: set[tuple[str, str]]   # templates Meta already holds (name, language): a second one with the same name in the same language is refused, like the real Graph

    def __init__(self, tokens: set[str] | None = None, *, clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self.tokens = tokens or {"fake-token"}
        self._clock = clock
        self._lock = threading.Lock()
        self.sent: list[dict[str, Any]] = []  # every accepted attempt: {phone_number_id, to, type, payload, wamid}
        self.refused: list[dict[str, Any]] = []
        self.templates_created: list[dict[str, Any]] = []
        self.meta_has = set()
        self.media_uploaded: list[dict[str, Any]] = []  # {phone_number_id, content_type, size, id}: the bytes themselves are not kept
        self.approved_templates: set[tuple[str, str]] = set()
        self.phones: dict[str, dict[str, Any]] = {}   # phone_number_id -> {display_phone_number, verified_name}: the numbers this token can reach
        self.pins: dict[str, str] = {}   # phone_number_id -> its two-step PIN: a registered number
        self.register_answers: list[tuple[int, int]] = []   # queued refusals (status, code) for the next register calls
        self.app_data: list[tuple[str, str]] = []   # (phone_number_id, sync_type) of every request that was taken, in order
        self.app_data_answers: list[tuple[int, int]] = []   # queued refusals (status, code) for the next smb_app_data calls
        self.subscribed: set[str] = set()   # WABA ids our app is subscribed to
        self.valid_codes: set[str] = set()   # Embedded Signup codes the fake accepts
        self.app_token: str | None = None   # `app_id|app_secret` the fake accepts for debug_token (None: it refuses every call)
        self.debug_override: dict[str, Any] | None = None   # a test can make debug_token answer ANY body (200)
        self.waba_phones: dict[str, set[str]] = {}   # a WhatsApp Business Account id -> the phone number ids it holds
        self.granted_wabas: dict[str, set[str]] = {}   # a code -> the WhatsApp Business Account ids that signup shared with us (debug_token's granular scopes); a code not listed shares none
        self._last_inbound: dict[str, datetime] = {}
        self._fail: dict[str, list[tuple[int, int]]] = {}
        self._counter = 0

    # ---- the test's controls
    def inbound_from(self, number: str, at: datetime | None = None) -> None:
        """The customer wrote to us: their 24-hour window opens (or is renewed)."""
        with self._lock:
            self._last_inbound[self._digits(number)] = at or self._clock()

    def approve_template(self, name: str, language: str) -> None:
        self.approved_templates.add((name, language))

    def fail(self, to: str, status: int, code: int, times: int = 1) -> None:
        with self._lock:
            self._fail.setdefault(self._digits(to), []).extend([(status, code)] * times)

    @staticmethod
    def _digits(number: str) -> str:
        return "".join(ch for ch in number if ch.isdigit())

    # ---- the API
    def handle(self, method: str, path: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, Any]]:
        auth = headers.get("authorization", "")
        if not auth.startswith("Bearer ") or auth[7:] not in self.tokens:
            return _error(401, 190, "Invalid OAuth access token.")
        subscribed = _SUBSCRIBED.match(path)
        if subscribed:
            if method == "POST":
                self.subscribed.add(subscribed.group("id"))
                return 200, {"success": True}
            if method == "DELETE":
                self.subscribed.discard(subscribed.group("id"))
                return 200, {"success": True}
        wp = re.match(r"^/?(?:v[0-9.]+/)?(?P<id>[0-9]+)/phone_numbers$", path)
        if method == "GET" and wp:
            return 200, {"data": [{"id": i} for i in sorted(self.waba_phones.get(wp.group("id"), set()))]}
        phone = _PHONE.match(path)
        if method == "GET" and phone:
            known = self.phones.get(phone.group("id"))
            return (200, {"id": phone.group("id"), **known}) if known else _error(400, 100, "Unsupported get request.")
        if method == "GET" and _TEMPLATES.match(path):   # the review state of what was submitted: approved ones as approved, the rest still pending
            return 200, {"data": [{"name": t["name"], "language": t["language"], "status": "APPROVED" if (t["name"], t["language"]) in self.approved_templates else "PENDING", "id": str(i)} for i, t in enumerate(self.templates_created)]}
        if method != "POST":
            return _error(405, 100, "Unsupported request.")
        media = _MEDIA.match(path)
        if media:
            return self._media(media.group("id"), headers, body)
        try:
            payload = json.loads(body)
        except ValueError:
            return _error(400, 100, "Invalid JSON.")
        if not isinstance(payload, dict):
            return _error(400, 100, "Invalid JSON.")
        found = _MESSAGES.match(path)
        if found:
            return self._message(found.group("id"), payload)
        found = _TEMPLATES.match(path)
        if found:
            return self._template(payload)
        found = _APP_DATA.match(path)
        if found:
            return self._app_data(found.group("id"), payload)
        found = _REGISTER.match(path)
        if found:
            return self._register(found.group("id"), payload)
        return _error(404, 100, "Unknown path.")

    def _app_data(self, phone_number_id: str, p: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        kind = p.get("sync_type")
        if set(p) != {"messaging_product", "sync_type"} or p["messaging_product"] != "whatsapp" or kind not in ("smb_app_state_sync", "history"):
            return _error(400, 100, "Invalid parameter.")
        if self.app_data_answers:
            status, code = self.app_data_answers.pop(0)
            return _error(status, code, "Refused by the fake.")
        if (phone_number_id, kind) in self.app_data:
            return _error(400, 100, "Already asked for.")
        self.app_data.append((phone_number_id, kind))
        return 200, {"messaging_product": "whatsapp", "request_id": f"FAKE-REQUEST-{len(self.app_data)}"}

    def _register(self, phone_number_id: str, p: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        pin = p.get("pin")
        if p.get("messaging_product") != "whatsapp" or not isinstance(pin, str) or not re.fullmatch(r"[0-9]{6}", pin):
            return _error(400, 100, "Invalid parameter.")
        if self.register_answers:
            status, code = self.register_answers.pop(0)
            return _error(status, code, "Refused by the fake.")
        if self.pins.setdefault(phone_number_id, pin) != pin:
            return _error(400, 133005, "Two-step verification PIN mismatch.")
        return 200, {"success": True}

    def _message(self, phone_number_id: str, p: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        if p.get("messaging_product") != "whatsapp":
            return _error(400, 100, "messaging_product is required.")
        to = p.get("to")
        if not isinstance(to, str) or not re.fullmatch(r"\+?[0-9]{8,15}", to):
            return _error(400, 100, "Invalid parameter: to.")
        kind = p.get("type")
        if kind == "text":
            text = p.get("text")
            if not isinstance(text, dict) or not isinstance(text.get("body"), str) or not text["body"] or len(text["body"]) > 4096:
                return _error(400, 100, "Invalid parameter: text.body.")
        elif kind == "image":
            image = p.get("image")
            if not isinstance(image, dict) or not (isinstance(image.get("link"), str) and image["link"].startswith(("http://", "https://")) or isinstance(image.get("id"), str)):
                return _error(400, 100, "Invalid parameter: image.")
            if isinstance(image.get("caption"), str) and len(image["caption"]) > 1024:
                return _error(400, 100, "Invalid parameter: image.caption.")
        elif kind == "audio":
            audio = p.get("audio")
            if not isinstance(audio, dict) or not isinstance(audio.get("id"), str) or audio["id"] not in {m["id"] for m in self.media_uploaded}:
                return _error(400, 100, "Invalid parameter: audio.")
        elif kind == "template":
            template = p.get("template")
            if not isinstance(template, dict) or not isinstance(template.get("name"), str) or not isinstance(template.get("language"), dict) or not isinstance(template["language"].get("code"), str):
                return _error(400, 100, "Invalid parameter: template.")
            for component in template.get("components") or []:
                for parameter in component.get("parameters") or []:
                    text = parameter.get("text", "")
                    if parameter.get("type") == "text" and (not text or "\n" in text or "\t" in text or "    " in text):
                        return _error(400, 132000, "Number of parameters does not match the expected number of params.")
            if (template["name"], template["language"]["code"]) not in self.approved_templates:
                return _error(404, 132001, "Template name does not exist in the translation.")
        else:
            return _error(400, 100, "Unsupported message type.")
        digits = self._digits(to)
        with self._lock:
            queued = self._fail.get(digits)
            if queued:
                status, code = queued.pop(0)
                self.refused.append({"phone_number_id": phone_number_id, "to": digits, "type": kind, "code": code})
                return _error(status, code, "Refused by the fake.")
            if kind != "template":
                last = self._last_inbound.get(digits)
                if last is None or self._clock() - last > timedelta(hours=24):
                    self.refused.append({"phone_number_id": phone_number_id, "to": digits, "type": kind, "code": 131047})
                    return _error(400, 131047, "Re-engagement message: more than 24 hours have passed since the customer last replied.")
            self._counter += 1
            wamid = f"wamid.FAKE{self._counter:06d}"
            self.sent.append({"phone_number_id": phone_number_id, "to": digits, "type": kind, "payload": p, "wamid": wamid})
        return 200, {"messaging_product": "whatsapp", "contacts": [{"input": to, "wa_id": digits}], "messages": [{"id": wamid}]}

    def _media(self, phone_number_id: str, headers: dict[str, str], body: bytes) -> tuple[int, dict[str, Any]]:
        """A multipart upload: accepted when it names messaging_product whatsapp and carries a file of an audio type WhatsApp takes; only its size and type are kept."""
        content_type = headers.get("content-type", "")
        if not content_type.startswith("multipart/form-data") or b'name="messaging_product"' not in body or b"whatsapp" not in body or b'name="file"' not in body:
            return _error(400, 100, "Invalid media upload.")
        found = re.search(rb'name="file".*?Content-Type: ([a-z/+.;= -]+)\r\n\r\n', body, re.S)
        kind = found.group(1).decode() if found else ""
        if kind not in ("audio/ogg; codecs=opus", "audio/ogg", "audio/mpeg", "audio/aac", "audio/mp4", "audio/amr"):
            return _error(400, 131053, "Media upload error: unsupported type.")
        with self._lock:
            self._counter += 1
            media_id = f"media.FAKE{self._counter:06d}"
            self.media_uploaded.append({"phone_number_id": phone_number_id, "content_type": kind, "size": len(body), "id": media_id})
        return 200, {"id": media_id}

    def _template(self, p: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        if not isinstance(p.get("name"), str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,59}", p["name"]) or p.get("category") not in ("UTILITY", "MARKETING", "AUTHENTICATION") or not isinstance(p.get("language"), str):
            return _error(400, 100, "Invalid parameter.")
        components = p.get("components")
        if not isinstance(components, list) or not any(c.get("type") == "BODY" and isinstance(c.get("text"), str) for c in components if isinstance(c, dict)):
            return _error(400, 100, "A body component is required.")
        for c in components:   # Meta: a quick-reply button has words of at most 25 characters; a MARKETING template carries the opt-out button
            if isinstance(c, dict) and c.get("type") == "BUTTONS" and not all(b.get("type") == "QUICK_REPLY" and isinstance(b.get("text"), str) and 1 <= len(b["text"]) <= 25 for b in c.get("buttons") or [] if isinstance(b, dict)):
                return _error(400, 100, "Invalid button.")
        with self._lock:
            if (p["name"], p["language"]) in self.meta_has or any((c["name"], c["language"]) == (p["name"], p["language"]) for c in self.templates_created):
                return 400, {"error": {"message": "Invalid parameter", "type": "OAuthException", "code": 100, "error_subcode": 2388024, "error_user_title": "Content in this language already exists",
                                       "error_user_msg": "Message template name already exists in this language", "fbtrace_id": "FAKE"}}
            self.templates_created.append(p)
            number = len(self.templates_created)
        return 200, {"id": f"90000000000{number}", "status": "PENDING", "category": p["category"]}

    # ---- an httpx transport so a GraphClient can be pointed at this object without a socket
    def transport(self) -> httpx.MockTransport:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.method == "GET" and request.url.path.endswith("/debug_token"):   # Meta's token inspection: which accounts the business token reaches (the app token `app_id|secret` in the Authorization header is the credential)
                if self.debug_override is not None:
                    return httpx.Response(200, json=self.debug_override)
                bearer = request.headers.get("authorization", "").removeprefix("Bearer ")
                token = request.url.params.get("input_token", "")
                code = token.removeprefix("fake-business-token:")
                if self.app_token is None or bearer != self.app_token or not token.startswith("fake-business-token:") or code not in self.valid_codes:
                    return httpx.Response(400, json=_error(400, 190, "Invalid token.")[1])
                return httpx.Response(200, json={"data": {"app_id": self.app_token.split("|")[0], "is_valid": True, "scopes": ["whatsapp_business_management", "whatsapp_business_messaging"],
                                                         "granular_scopes": [{"scope": "whatsapp_business_management", "target_ids": sorted(self.granted_wabas.get(code, set()))}]}})
            if request.method == "GET" and _OAUTH.match(request.url.path):   # no bearer token here: the client id, the secret and the code are the credentials
                ok = request.url.params.get("code") in self.valid_codes and bool(request.url.params.get("client_secret"))
                return httpx.Response(200, json={"access_token": "fake-business-token:" + str(request.url.params.get("code")), "token_type": "bearer"}) if ok else httpx.Response(400, json=_error(400, 100, "Invalid verification code.")[1])
            status, body = self.handle(request.method, request.url.path, {k.lower(): v for k, v in request.headers.items()}, request.content)
            return httpx.Response(status, json=body)

        return httpx.MockTransport(handler)
