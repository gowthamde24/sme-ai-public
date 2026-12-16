"""What the mail provider's events change (docs/contracts/signup-bounces.md). A keyed one-way hash of the recipient is the only thing kept: no address, no subject, no bounce text."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
from collections.abc import Callable, Mapping
from typing import Any, Protocol

from app.signup_bounces import svix

logger = logging.getLogger("app.signup_bounces")

_ADDRESS = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}$")
Kind = str   # bounced_permanent | bounced_temporary | complained | delivered | delayed


class MailEventRepository(Protocol):
    def record(self, token: str, event_id: str, kind: str, email_hash: str, purpose: str | None) -> dict[str, Any]: ...
    def delivery(self, token: str, email_hash: str) -> str: ...
    def suppressed(self, token: str, email_hash: str) -> bool: ...


def normal(address: str) -> str:
    return address.strip().lower()


def kind_of(event: Mapping[str, Any]) -> Kind | None:
    """The closed kind of one provider event, or None for an event we do not use."""
    t = event.get("type")
    data: Mapping[str, Any] = event["data"] if isinstance(event.get("data"), dict) else {}
    if t == "email.bounced":
        bounce: Mapping[str, Any] = data["bounce"] if isinstance(data.get("bounce"), dict) else {}
        return "bounced_permanent" if bounce.get("type") == "Permanent" else "bounced_temporary"
    return {"email.complained": "complained", "email.delivered": "delivered", "email.delivery_delayed": "delayed"}.get(str(t))


class AccountUnavailable(Exception):
    """The receiver's database account is missing or could not sign in."""


class BounceService:
    def __init__(self, repo: MailEventRepository, key: bytes, secret: str, *, clock: Callable[[], float] | None = None, account: Callable[[], str] | None = None) -> None:
        self._repo, self._key, self._secret = repo, key, secret
        self._clock = clock
        self._account = account   # the database account of the receiver (the scheduler login); its OWN, not the connectors' (16 Dec 2026: with the connectors off the receiver answered 404 for every real event)

    def account_token(self) -> str:
        """The scheduler account's token. Raises AccountUnavailable when there is no account or it cannot sign in (the route answers 503, so the provider sends the event again)."""
        if self._account is None:
            raise AccountUnavailable
        try:
            return self._account()
        except Exception as exc:  # noqa: BLE001 - a sign-in failure of any kind is "not available right now", never a 500
            logger.warning("signup_bounces: the receiver account could not sign in (%s)", exc.__class__.__name__)
            raise AccountUnavailable from None

    def email_hash(self, address: str) -> str:
        return hmac.new(self._key, b"mail:" + normal(address).encode(), hashlib.sha256).hexdigest()

    def receive(self, token: str | Callable[[], str], headers: Mapping[str, str], raw: bytes) -> int:
        """Verify, then store each recipient's event once. Returns how many rows were offered to the database. Raises svix.SignatureRejected or ValueError (a body that is not an event)."""
        kwargs = {"clock": self._clock} if self._clock else {}
        event_id = svix.verify(headers, raw, self._secret, **kwargs)
        try:
            event = json.loads(raw)
        except ValueError:
            raise ValueError("payload") from None
        if not isinstance(event, dict):
            raise ValueError("payload")
        kind = kind_of(event)
        if kind is None:
            return 0
        data: Mapping[str, Any] = event["data"] if isinstance(event.get("data"), dict) else {}
        tags: Mapping[str, Any] = data["tags"] if isinstance(data.get("tags"), dict) else {}
        raw_purpose = tags.get("purpose")
        purpose = raw_purpose if isinstance(raw_purpose, str) and re.fullmatch(r"[a-z_]{1,30}", raw_purpose) else None
        recipients: list[Any] = data["to"] if isinstance(data.get("to"), list) else []
        account = token() if callable(token) else token   # the database account is asked for only AFTER the signature held
        sent = 0
        for n, address in enumerate(a for a in recipients if isinstance(a, str) and _ADDRESS.match(a.strip())):
            self._repo.record(account, f"{event_id}:{n}", kind, self.email_hash(address), purpose)
            sent += 1
        return sent

    def delivery_state(self, token: str, address: str | None) -> str:
        """unknown | delivered | delayed | bounced | blocked, for the signed-in person's own address."""
        if not address or not _ADDRESS.match(address.strip()):
            return "unknown"
        try:
            got = self._repo.delivery(token, self.email_hash(address))
        except Exception as exc:  # noqa: BLE001 - never breaks the sign-up status
            logger.warning("signup_bounces: delivery state unreadable (%s)", exc.__class__.__name__)
            return "unknown"
        return got if got in ("unknown", "delivered", "delayed", "bounced", "blocked") else "unknown"

    def is_blocked(self, token: str, address: str) -> bool:
        try:
            return self._repo.suppressed(token, self.email_hash(address))
        except Exception as exc:  # noqa: BLE001 - when unsure, the mail goes (a block list must not stop a receipt by accident)
            logger.warning("signup_bounces: block list unreadable (%s)", exc.__class__.__name__)
            return False
