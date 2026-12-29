"""Handing a webhook notification to the database (job BR, ADR 0076).

The API verified the signature; here each event becomes ONE call of a channel-principal function, with the channel principal's own token (the account `CHANNEL_AGENT_EMAIL`, registered by the operator,
no workspace, no table). What the webhook says is UNTRUSTED content: it is stored as the customer's words (an enquiry), cleaned of control characters and capped, and never obeyed: an inbound message
cannot approve, send, change a price or switch anything, whatever it says.

An opt-out ("STOP", and the same in Hindi, Telugu, Kannada) suppresses the contact in the same call that stores the message. The number's suppression key (an HMAC with the API's key; the key never
reaches the database) is made here. A transient failure of the data layer raises (the route answers 500 and Meta tries again, days if need be); everything is idempotent on the WhatsApp message id."""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.outcomes.recorder import OutcomeRecorder
from app.suppression.keys import PHONE, WA_USER, KeyRing
from app.tenancy.repository import TokenRejected
from app.whatsapp import optout
from app.whatsapp.repository import WhatsAppRepository
from app.whatsapp.webhook import AccountEvent, Event, Inbound, PhoneMessage, Status

logger = logging.getLogger("app.whatsapp.ingest")

TEXT_MAX = 4000
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f​  ‪-‮⁦-⁩﻿]")


class TokenSource(Protocol):
    def token(self) -> str: ...
    def invalidate(self) -> None: ...


def clean_text(text: str | None) -> str | None:
    """Control characters, direction overrides and zero-width characters out (a message must not be able to hide or reorder what a person reads), NFC, trimmed, capped."""
    if text is None:
        return None
    cleaned = _CONTROL.sub("", unicodedata.normalize("NFC", text)).strip()
    return cleaned[:TEXT_MAX] or None


@dataclass
class IngestResult:
    stored: int = 0
    optouts: int = 0
    statuses: int = 0
    duplicates: int = 0
    phone: int = 0   # coexistence: messages the shop sent from its phone, and Meta switching a number off or on
    ignored: int = 0  # unknown number, gate closed, unknown message
    outcomes: dict[str, int] = field(default_factory=dict)

    def count(self, outcome: str) -> None:
        self.outcomes[outcome] = self.outcomes.get(outcome, 0) + 1


class WhatsAppIngest:
    def __init__(self, repository: WhatsAppRepository, session: TokenSource, key_ring: KeyRing, outcomes: OutcomeRecorder | None = None, *, coexistence: bool = False,
                 customer_photos: bool = False) -> None:
        self._repository = repository
        self._session = session
        self._keys = key_ring
        self._outcomes = outcomes   # job DM: the outcome of a follow-up, read from the customer's reply
        self._coexistence = coexistence   # WHATSAPP_COEXISTENCE: off, the phone's messages and Meta's account events are ignored
        self._photos = customer_photos   # CUSTOMER_PHOTOS: off, a photo stays a line in the chat

    def handle(self, events: list[Event]) -> IngestResult:
        result = IngestResult()
        for event in events:
            try:
                self._one(event, result)
            except TokenRejected:
                self._session.invalidate()
                self._one(event, result)  # once more with a fresh sign-in; a second refusal raises
        logger.info("whatsapp webhook handled: stored=%d optouts=%d statuses=%d duplicates=%d phone=%d ignored=%d", result.stored, result.optouts, result.statuses, result.duplicates, result.phone, result.ignored)
        return result

    def _one(self, event: Event, result: IngestResult) -> None:
        if isinstance(event, (PhoneMessage, AccountEvent)) and not self._coexistence:
            result.ignored += 1
            return
        token = self._session.token()
        if isinstance(event, Inbound):
            self._inbound(token, event, result)
        elif isinstance(event, Status):
            self._status(token, event, result)
        elif isinstance(event, PhoneMessage):
            self._phone(token, event, result)
        else:
            answer = self._repository.ingest_account_event(token, {"p_waba_id": event.waba_id, "p_event": event.event})
            self._counted(str(answer.get("outcome")), ("applied",), result)

    def _counted(self, outcome: str, done: tuple[str, ...], result: IngestResult) -> None:
        result.count(outcome)
        if outcome in done:
            result.phone += 1
        elif outcome == "duplicate":
            result.duplicates += 1
        else:
            result.ignored += 1

    def _phone(self, token: str, event: PhoneMessage, result: IngestResult) -> None:
        digits = "".join(ch for ch in event.to if ch.isdigit())
        phone_key = self._keys.key_for(PHONE, "+" + digits) if event.original is None else None
        if event.original is None and phone_key is None:
            result.ignored += 1
            result.count("bad_number")
            return
        answer = self._repository.ingest_phone_message(
            token,
            {
                "p_phone_number_id": event.phone_number_id,
                "p_wamid": event.wamid,
                "p_to": digits or None,
                "p_kind": event.kind if re.fullmatch(r"[a-z_]{2,30}", event.kind) else "unsupported",
                "p_text": clean_text(event.text),
                "p_sent_at": event.sent_at.isoformat() if event.sent_at else None,
                "p_phone_hmac": phone_key,
                "p_original": event.original,
                **({"p_waba_id": event.only_account} if event.only_account is not None else {}),
            },
        )
        self._counted(str(answer.get("outcome")), ("stored", "noted", "updated"), result)

    def _inbound(self, token: str, event: Inbound, result: IngestResult) -> None:
        if event.user_id is not None:
            self._inbound_without_number(token, event, result)
            return
        digits = "".join(ch for ch in event.sender if ch.isdigit())
        phone_key = self._keys.key_for(PHONE, "+" + digits)
        if phone_key is None:
            result.ignored += 1
            result.count("bad_number")
            return
        text = clean_text(event.text)
        answer: dict[str, Any] = self._repository.ingest_inbound(
            token,
            {
                "p_phone_number_id": event.phone_number_id,
                "p_wamid": event.wamid,
                "p_from": digits,
                "p_profile_name": clean_text(event.name),
                "p_kind": "button_marketing_stop" if event.marketing_stop else (event.kind if re.fullmatch(r"[a-z_]{2,30}", event.kind) else "unsupported"),   # the database withdraws marketing consent in the same transaction that stores the message
                "p_text": text,
                "p_sent_at": event.sent_at.isoformat() if event.sent_at else None,
                "p_phone_hmac": phone_key,
                "p_hmac_version": self._keys.current.version,
                "p_optout": optout.is_optout(text),
            },
        )
        outcome = str(answer.get("outcome"))
        result.count(outcome)
        if outcome == "stored":
            result.stored += 1
            if answer.get("optout"):
                result.optouts += 1
            self._photo(token, event, answer)
            if self._outcomes is not None:
                self._outcomes.after_inbound(token, answer, text, event.sent_at)
            if event.referral and answer.get("lead_id") and answer.get("tenant_id"):   # the chat started from an Instagram/Facebook ad: that is the lead's source (a failure here never loses the message)
                try:
                    self._repository.ad_referral(token, {"p_tenant_id": answer["tenant_id"], "p_lead_id": answer["lead_id"], "p_ad_id": event.referral.get("ad_id"), "p_headline": event.referral.get("headline"),
                                                         "p_click_id": event.referral.get("click_id")})
                except Exception as exc:   # noqa: BLE001
                    logger.warning("an ad referral could not be recorded: %s", exc.__class__.__name__)
        elif outcome == "duplicate":
            result.duplicates += 1
        else:
            result.ignored += 1

    def _photo(self, token: str, event: Inbound, answer: dict[str, Any]) -> None:
        """The message is stored; if it was a photo, Meta's id of it is noted for the worker, which fetches it. Nothing is fetched here, and a failure only means that the chat keeps its line."""
        if not self._photos or event.media_id is None or not answer.get("tenant_id") or not answer.get("enquiry_id"):
            return
        try:
            self._repository.customer_photo(token, {"p_tenant_id": answer["tenant_id"], "p_enquiry_id": answer["enquiry_id"], "p_media_id": event.media_id})
        except Exception as exc:   # noqa: BLE001
            logger.warning("a customer's photo could not be noted: %s", exc.__class__.__name__)

    def _inbound_without_number(self, token: str, event: Inbound, result: IngestResult) -> None:
        """A customer Meta gave no number for (they use a WhatsApp username). The message is kept on a lead so it is not lost; the person is found again by a keyed hash of Meta's id (never the id itself).
        No consent is recorded and nothing can be sent to them from here: the business answers from its own phone. "STOP" stops them the same way."""
        user_key = self._keys.key_for(WA_USER, event.user_id)
        if user_key is None:
            result.ignored += 1
            result.count("bad_user_id")
            return
        text = clean_text(event.text)
        answer: dict[str, Any] = self._repository.ingest_inbound_user(
            token,
            {
                "p_phone_number_id": event.phone_number_id,
                "p_wamid": event.wamid,
                "p_profile_name": clean_text(event.name),
                "p_kind": "button_marketing_stop" if event.marketing_stop else (event.kind if re.fullmatch(r"[a-z_]{2,30}", event.kind) else "unsupported"),
                "p_text": text,
                "p_sent_at": event.sent_at.isoformat() if event.sent_at else None,
                "p_user_hmac": user_key,
                "p_hmac_version": self._keys.current.version,
                "p_optout": optout.is_optout(text),
            },
        )
        outcome = str(answer.get("outcome"))
        result.count(outcome)
        if outcome == "stored":
            result.stored += 1
            if answer.get("optout"):
                result.optouts += 1
            self._photo(token, event, answer)
        elif outcome == "duplicate":
            result.duplicates += 1
        else:
            result.ignored += 1

    def _status(self, token: str, event: Status, result: IngestResult) -> None:
        answer = self._repository.ingest_status(
            token,
            {
                "p_phone_number_id": event.phone_number_id,
                "p_wamid": event.wamid,
                "p_status": event.status,
                "p_at": event.at.isoformat() if event.at else None,
                "p_error_code": event.error_code,
                "p_callback": event.callback,
            },
        )
        outcome = str(answer.get("outcome"))
        result.count(outcome)
        if outcome == "recorded":
            result.statuses += 1
        elif outcome == "duplicate":
            result.duplicates += 1
        else:
            result.ignored += 1
