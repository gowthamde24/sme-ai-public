"""The one interface every WhatsApp provider sits behind (docs/contracts/wa-providers.md). Meta's Cloud API is the first implementation (`meta_channel.MetaCloudAdapter`, the code that was already here, moved behind it),
360dialog the second (`dialog360.Dialog360Adapter`). A provider is chosen by the connection's `provider` word (`registry.py`); nothing outside this package branches on a provider name.

What an adapter does, for ONE connection (one workspace, one number):
  identity()       who this connection is: the provider, the account and number it is bound to
  verify_webhook() authenticate the sender of a webhook body (a signature, or the per-connection secret), cross-check the account the body names against the connection, and read it into the
                   internal events `Inbound` and `Status` (app/whatsapp/webhook.py) that the ingest already takes. A body that is not authentic, or names another account, is REFUSED: nothing is read from it
  parse()          the same reading without authentication (tests, and the callers that authenticated already)
  send_text()      a free-text message (inside the 24-hour window)
  send_template()  an approved template
  list_templates() the provider's templates with their decisions, or None when the provider did not answer
  check_access()   "can this key reach this account", no message sent

The closed words an adapter answers with carry nothing from the provider's own text: a failure is a `SendResult` failure code (app/outbox/adapter.py) or an `Access.reason`; a refused webhook is a `WebhookRefused`
whose `reason` is one word. Nothing here logs a phone number, a message text or a secret."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.outbox.adapter import SendResult
from app.whatsapp.webhook import Event

REFUSAL_REASONS = ("bad_signature", "bad_secret", "bad_body", "wrong_account", "too_large")


class WebhookRefused(Exception):
    """A webhook body that must not be read. `reason` is one of REFUSAL_REASONS; nothing else is carried."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Connection:
    """One workspace's connection through a provider, as the database answers it (`wa_connection_for`): the workspace is THIS row's, never anything a message body says. The secret hash is SHA-256 of the per-connection secret."""

    connection_id: uuid.UUID
    tenant_id: uuid.UUID
    provider: str
    waba_id: str
    phone_number_id: str
    display_phone: str | None = None
    secret_hash: str = field(default="", repr=False)


@dataclass(frozen=True)
class Identity:
    provider: str
    account_ref: str | None   # the WhatsApp Business Account id
    number_ref: str | None   # the phone number id
    display_number: str | None = None


@dataclass(frozen=True)
class Access:
    ok: bool
    reason: str | None = None   # credentials_rejected | rate_limited | unavailable | not_configured
    account_ref: str | None = None   # the account the credential belongs to, when the provider says it
    numbers: tuple[str, ...] | None = None   # the number ids the account holds, when the provider says them (None: not said)


@dataclass(frozen=True)
class TemplateInfo:
    name: str
    language: str
    status: str
    rejected_reason: str | None = None


class WaChannel(Protocol):
    provider: str

    def identity(self) -> Identity: ...

    def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> list[Event]: ...

    def parse(self, payload: Any) -> list[Event]: ...

    def send_text(self, to: str, text: str, *, callback: str | None = None) -> SendResult: ...

    def send_template(self, to: str, name: str, language: str, variables: list[str], *, callback: str | None = None, opt_out: bool = False) -> SendResult: ...

    def list_templates(self) -> list[TemplateInfo] | None: ...

    def check_access(self) -> Access: ...


def lowered(headers: Mapping[str, str]) -> dict[str, str]:
    """Header names compared case-insensitively."""
    return {str(k).lower(): str(v) for k, v in headers.items()}
