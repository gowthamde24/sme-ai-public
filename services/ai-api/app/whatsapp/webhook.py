"""Meta's webhook, parsed (job BR). Pure functions: the signature check, the verification handshake and the reading of a notification into events. No I/O, nothing logged.

Documented behaviour (developers.facebook.com/documentation/business-messaging/whatsapp/webhooks, read 2026-10-12):
  * GET  ?hub.mode=subscribe&hub.verify_token=…&hub.challenge=…  -> compare the token, answer 200 with the challenge
  * POST body + header `X-Hub-Signature-256: sha256=<hex>`       -> HMAC-SHA256 of the body with the app secret; anything else is not Meta
  * answer 200 quickly; Meta retries a failure for days (and may batch up to 1,000 updates), so every event must be handled idempotently
  * shape: {object: "whatsapp_business_account", entry: [{id, changes: [{field: "messages", value: {metadata: {phone_number_id}, contacts: [{profile: {name}, wa_id}],
            messages: [{from, id, timestamp, type, text: {body}}], statuses: [{id, status, timestamp, recipient_id, biz_opaque_callback_data, errors: [{code}]}]}}]}]}

The signature is computed over the RAW body bytes, never over a parsed-and-rewritten body."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any

from app.whatsapp.first_templates import OPT_OUT_PAYLOAD

MAX_BODY_BYTES = 3 * 1024 * 1024  # Meta: payloads up to 3 MB
MAX_EVENTS = 1000  # Meta: up to 1,000 updates in one POST
# Meta's business-scoped user id: an ISO country code, a dot, optionally "ENT." (a parent id), up to 128 letters and digits
BSUID = re.compile(r"[A-Z]{2}\.(?:ENT\.)?[A-Za-z0-9]{1,128}")
# Coexistence: the phone's old chats and its contact list. We never subscribe to these two; if Meta sends them all the same they are dropped at the door, never parsed into anything, kept or logged.
DROPPED_FIELDS = ("history", "smb_app_state_sync")
MAX_DROPPED_BYTES = 32 * 1024 * 1024   # the most that is read (never held) of a notification over MAX_BODY_BYTES
_SIGNATURE = re.compile(r"sha256=[0-9a-f]{64}")
# the name of a change. Inside a quoted text every quote is escaped, so this can only be a real key
_FIELD = re.compile(rb'"field"\s{0,32}:\s{0,32}"([^"\\]{0,64})"')
_FIELD_MAX = 7 + 32 + 1 + 32 + 66
TEXT_KINDS = {"text"}


def sign(body: bytes, secret: str) -> str:
    """The header value Meta would send: "sha256=<hex>"."""
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def signature_ok(body: bytes, header: str | None, secret: str | None) -> bool:
    if not secret or not header:
        return False
    return hmac.compare_digest(sign(body, secret), header.strip())


def dropped(payload: Any) -> Counter[str]:
    """How many changes of each dropped field a notification holds. Only the two field names, never what is in them."""
    entries = payload.get("entry") if isinstance(payload, dict) else None
    changes = [c for e in entries if isinstance(e, dict) and isinstance(e.get("changes"), list) for c in e["changes"]] if isinstance(entries, list) else []
    return Counter(c["field"] for c in changes if isinstance(c, dict) and c.get("field") in DROPPED_FIELDS)


def signature_shaped(header: str | None) -> bool:
    return header is not None and _SIGNATURE.fullmatch(header.strip()) is not None


class OversizedScan:
    """A notification too big to hold, read piece by piece: its signature is worked out and its field names are counted; every piece is forgotten at once."""

    def __init__(self, secrets: Iterable[str]) -> None:
        self._macs = [hmac.new(s.encode(), b"", hashlib.sha256) for s in secrets if s]
        self._tail = b""
        self.size = 0
        self.fields: Counter[str] = Counter()

    def feed(self, piece: bytes) -> None:
        self.size += len(piece)
        for mac in self._macs:
            mac.update(piece)
        window = self._tail + piece
        end = 0
        for found in _FIELD.finditer(window):
            self.fields[found.group(1).decode("latin-1")] += 1
            end = found.end()
        self._tail = window[max(end, len(window) - _FIELD_MAX):]   # a name cut in two by the pieces is found with the next one, and none is counted twice

    def signed(self, header: str | None) -> bool:
        """Signed by our app or by a business's own (which of them does not matter: nothing in the notification is acted on)."""
        given = (header or "").strip()
        return any([hmac.compare_digest("sha256=" + mac.hexdigest(), given) for mac in self._macs])

    def only_dropped(self) -> bool:
        return bool(self.fields) and set(self.fields) <= set(DROPPED_FIELDS)


def waba_ids(body: bytes) -> list[str] | None:
    """The WhatsApp Business Account ids a notification names (`entry[].id`), read BEFORE the signature is trusted, only to choose which secret to check it with. None when the body is not the expected shape."""
    try:
        payload = json.loads(body)
    except ValueError:
        return None
    entries = payload.get("entry") if isinstance(payload, dict) else None
    if not isinstance(entries, list) or not entries:
        return None
    ids = [e.get("id") for e in entries if isinstance(e, dict)]
    return [str(i) for i in ids] if len(ids) == len(entries) and all(isinstance(i, str) and i.isdigit() for i in ids) else None


def signature_ok_for_accounts(body: bytes, header: str | None, secrets: Mapping[str, str]) -> bool:
    """A business's OWN app signed this: every account the body names must have its own secret listed and the signature must match THAT secret for each. A body that also names an account we have no secret for (ours, or another business's) is refused,
    so a business's secret can never vouch for anyone else's account."""
    if not secrets:
        return False
    ids = waba_ids(body)
    return bool(ids) and all(signature_ok(body, header, secrets.get(i)) for i in ids or [])


def parse_app_secrets(raw: str | None) -> dict[str, str]:
    """WHATSAPP_APP_SECRETS: a JSON object of account id (digits) to app secret. A malformed value stops the start (never a silent fallback to nothing)."""
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except ValueError:
        raise ValueError("WHATSAPP_APP_SECRETS must be a JSON object of account id to app secret") from None
    if not isinstance(parsed, dict) or not all(isinstance(k, str) and k.isdigit() and isinstance(v, str) and v for k, v in parsed.items()):
        raise ValueError("WHATSAPP_APP_SECRETS must be a JSON object of account id to app secret")
    return dict(parsed)


def verify_challenge(mode: str | None, token: str | None, challenge: str | None, expected: str | None) -> str | None:
    """The challenge to answer with, or None when this is not a valid verification (wrong mode, wrong token, no token configured). The challenge is an integer; anything else is refused."""
    if mode != "subscribe" or not expected or not token or challenge is None:
        return None
    if not hmac.compare_digest(token.encode(), expected.encode()):
        return None
    return challenge if challenge.isdigit() and len(challenge) <= 20 else None


@dataclass(frozen=True)
class Inbound:
    phone_number_id: str
    wamid: str
    sender: str = field(repr=False)  # digits with the country code
    name: str | None = field(repr=False)
    kind: str  # text, image, audio, video, document, location, button, interactive, sticker, contacts, unsupported
    text: str | None = field(repr=False)
    sent_at: datetime | None
    marketing_stop: bool = False   # the customer tapped the marketing opt-out button ("Stop promotions") on one of our marketing templates
    referral: dict[str, str] | None = field(default=None, repr=False)   # a Click-to-WhatsApp ad: {ad_id, headline, click_id} (the ad's own words, never the message)
    user_id: str | None = field(default=None, repr=False)   # Meta's business-scoped user id, ONLY when Meta did not give the number (a customer with a WhatsApp username): `sender` is "" then


@dataclass(frozen=True)
class Status:
    phone_number_id: str
    wamid: str
    status: str  # sent | delivered | read | failed
    at: datetime | None
    error_code: int | None
    callback: str | None


@dataclass(frozen=True)
class PhoneMessage:
    """Coexistence: the shop wrote (or changed, or took back) a message in the WhatsApp Business app on its phone (`smb_message_echoes`)."""

    phone_number_id: str
    wamid: str
    to: str = field(repr=False)   # the customer's digits; "" for an edit or a take-back
    kind: str = "text"
    text: str | None = field(default=None, repr=False)
    sent_at: datetime | None = None
    original: str | None = None   # an edit or a take-back: the message it changes
    entry_id: str = field(default="", compare=False)   # the account the notification is filed under (`entry[].id`)
    only_account: str | None = field(default=None, compare=False)   # set for a business's own app: the number must belong to this account


@dataclass(frozen=True)
class AccountEvent:
    """Meta switched a number off or on again (`account_update`)."""

    waba_id: str
    event: str   # PARTNER_REMOVED | ACCOUNT_OFFBOARDED | ACCOUNT_RECONNECTED
    entry_id: str = field(default="", compare=False)


Event = Inbound | Status | PhoneMessage | AccountEvent

ACCOUNT_EVENTS = ("PARTNER_REMOVED", "ACCOUNT_OFFBOARDED", "ACCOUNT_RECONNECTED")


def _echo(phone_number_id: str, m: Any) -> PhoneMessage | None:
    if not isinstance(m, dict) or not isinstance(m.get("id"), str):
        return None
    kind = str(m.get("type") or "unsupported")
    when = _when(m.get("timestamp"))
    if kind in ("edit", "revoke"):
        change = m.get(kind)
        if not isinstance(change, dict) or not isinstance(change.get("original_message_id"), str):
            return None
        new = change.get("message")
        text = _text_of(new, str(new.get("type") or "")) if isinstance(new, dict) else None
        return PhoneMessage(phone_number_id, m["id"], "", kind, text if isinstance(text, str) else None, when, change["original_message_id"])
    if kind in ("reaction", "system", "ephemeral") or not isinstance(m.get("to"), str):
        return None   # no number to place it under (Meta may leave it out): nothing is stored
    text = _text_of(m, kind)
    return PhoneMessage(phone_number_id, m["id"], m["to"], kind, text if isinstance(text, str) else None, when)


def _account_event(entry: dict[str, Any], value: dict[str, Any]) -> AccountEvent | None:
    event = value.get("event")
    if event not in ACCOUNT_EVENTS:
        return None
    info = value.get("waba_info")
    waba = info.get("waba_id") if event == "PARTNER_REMOVED" and isinstance(info, dict) else None if event == "PARTNER_REMOVED" else entry.get("id")   # for a removal `entry.id` is OUR business, not the shop's account
    return AccountEvent(waba, event, str(entry.get("id") or "")) if isinstance(waba, str) and waba.isdigit() else None


def _when(raw: Any) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(str(raw)), UTC)
    except (ValueError, OverflowError, OSError, TypeError):
        return None


def _text_of(message: dict[str, Any], kind: str) -> str | None:
    """What a person wrote, whichever way they wrote it: a text, a caption, a tapped button or list row."""
    if kind == "text":
        text = message.get("text")
        return text.get("body") if isinstance(text, dict) else None
    if kind == "button":
        button = message.get("button")
        return (button.get("text") or button.get("payload")) if isinstance(button, dict) else None
    if kind == "interactive":
        interactive = message.get("interactive")
        if isinstance(interactive, dict):
            for key in ("button_reply", "list_reply"):
                reply = interactive.get(key)
                if isinstance(reply, dict):
                    return reply.get("title") or reply.get("id")
        return None
    body = message.get(kind)
    return body.get("caption") if isinstance(body, dict) else None


def _marketing_stop(message: dict[str, Any], kind: str) -> bool:
    """A tap on the marketing opt-out quick-reply button: a `button` message whose payload is the one we sent with the template (never decided by the button's words)."""
    button = message.get("button")
    return kind == "button" and isinstance(button, dict) and button.get("payload") == OPT_OUT_PAYLOAD


def _referral(value: Any) -> dict[str, str] | None:
    """The ad a chat started from (WhatsApp Cloud API `referral`, source_type "ad"): only its id, headline and click id, in the shapes the database takes; anything else is not an ad."""
    if not isinstance(value, dict) or value.get("source_type") != "ad":
        return None
    out: dict[str, str] = {}
    for key, name, pattern in (("source_id", "ad_id", r"[A-Za-z0-9_.:-]{1,64}"), ("ctwa_clid", "click_id", r"[A-Za-z0-9_.:-]{1,200}")):
        got = value.get(key)
        if isinstance(got, str) and re.fullmatch(pattern, got):
            out[name] = got
    headline = value.get("headline")
    if isinstance(headline, str) and headline.strip():
        out["headline"] = " ".join(headline.split())[:120]
    return out or None


def bound_to_signer(events: list[Event]) -> list[Event]:
    """For a notification signed with a business's OWN app secret (the signature vouches for the `entry[].id` accounts only): an account event that names any other account is dropped, and an echo is accepted only for a number of that account."""
    out: list[Event] = []
    for event in events:
        if isinstance(event, AccountEvent):
            if event.waba_id == event.entry_id:
                out.append(event)
        elif isinstance(event, PhoneMessage):
            out.append(replace(event, only_account=event.entry_id or "0"))
        else:
            out.append(event)
    return out


def parse(payload: Any) -> list[Event]:
    """Every message and status in a notification, in order. Malformed pieces are skipped, never raised: a bad entry must not stop the good ones (and must not make Meta retry for a week)."""
    events: list[Event] = []
    if not isinstance(payload, dict) or payload.get("object") != "whatsapp_business_account":
        return events
    for entry in payload.get("entry") or []:
        for change in (entry.get("changes") or []) if isinstance(entry, dict) else []:
            if not isinstance(change, dict) or change.get("field") not in ("messages", "smb_message_echoes", "account_update") or not isinstance(change.get("value"), dict):
                continue
            value = change["value"]
            if change["field"] == "account_update":
                account = _account_event(entry, value)
                if account is not None:
                    events.append(account)
                continue
            metadata = value.get("metadata")
            phone_number_id = metadata.get("phone_number_id") if isinstance(metadata, dict) else None
            if not isinstance(phone_number_id, str) or not phone_number_id:
                continue
            if change["field"] == "smb_message_echoes":
                events += [replace(e, entry_id=str(entry.get("id") or "")) for e in (_echo(phone_number_id, m) for m in value.get("message_echoes") or []) if e is not None]
                if len(events) > MAX_EVENTS:
                    return events[:MAX_EVENTS]
                continue
            names = {c.get("wa_id"): (c.get("profile") or {}).get("name") for c in value.get("contacts") or [] if isinstance(c, dict) and isinstance(c.get("profile"), dict)}
            # a customer who uses a WhatsApp username may come WITHOUT a number: only `from_user_id` (Meta, "Business-scoped user IDs", since April 2026). The person is kept by a keyed hash of that id;
            # their profile name is matched by the contact's `user_id`. The username itself is never read.
            names_by_user = {c.get("user_id"): (c.get("profile") or {}).get("name") for c in value.get("contacts") or [] if isinstance(c, dict) and isinstance(c.get("profile"), dict)}
            for m in value.get("messages") or []:
                if not isinstance(m, dict) or not isinstance(m.get("id"), str):
                    continue
                user_id = m.get("from_user_id") if not isinstance(m.get("from"), str) and isinstance(m.get("from_user_id"), str) and BSUID.fullmatch(m["from_user_id"]) else None
                if not isinstance(m.get("from"), str) and user_id is None:
                    continue
                kind = str(m.get("type") or "unsupported")
                if kind in ("reaction", "system", "request_welcome", "ephemeral"):
                    continue  # not a message to answer
                text = _text_of(m, kind)
                name = names_by_user.get(user_id) if user_id is not None else names.get(m["from"])
                events.append(Inbound(phone_number_id, m["id"], "" if user_id is not None else m["from"], name if isinstance(name, str) else None, kind, text if isinstance(text, str) else None, _when(m.get("timestamp")),
                                      _marketing_stop(m, kind), _referral(m.get("referral")), user_id))
            for s in value.get("statuses") or []:
                if not isinstance(s, dict) or not isinstance(s.get("id"), str) or s.get("status") not in ("sent", "delivered", "read", "failed"):
                    continue
                errors = s.get("errors")
                code = errors[0].get("code") if isinstance(errors, list) and errors and isinstance(errors[0], dict) else None
                callback = s.get("biz_opaque_callback_data")
                events.append(Status(phone_number_id, s["id"], s["status"], _when(s.get("timestamp")), code if isinstance(code, int) else None, callback if isinstance(callback, str) else None))
            if len(events) > MAX_EVENTS:
                return events[:MAX_EVENTS]
    return events
