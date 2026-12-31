"""The e-mails of a workspace that went read-only (job DI, owner decision 25 Oct 2026): at day 1, 30, 60 and 83 of read-only the Owners are told, in plain words, that the workspace is read-only, what still works,
and the day the data will be deleted. Only a FAKE sender exists (it sends nothing anywhere: it keeps the message in memory and logs one constant line); a real one (SMTP) is a later job and needs the owner's
written approval (ADR 0017). No amount, no customer, no child and no business data is in a message: the business's name, a date and a count of days.

The worker asks the database which reminders are due (only while the platform's billing switch is on), sends each through the sender, and marks it. The order is: send, mark; a failed
send is NOT marked. What failed waits longer each time, and the database keeps who has the mail already, so a mark that failed is not a second e-mail (app/claim_waits.py, migration 20261231998806)."""

from __future__ import annotations

import html
import json
import logging
import os
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache, partial
from pathlib import Path
from typing import Any, Protocol

import httpx

from app.claim_waits import mail_owners
from app.rpc_base import RpcClient

logger = logging.getLogger("app.billing.mail")
DAYS = (1, 30, 60, 83)
PENDING_DAYS = (30, 60, 90)
TRIAL_DAYS = (11, 13)
MAIL_LANGUAGES = ("en", "te", "hi")
MAIL_DATA = Path(__file__).resolve().parent / "data" / "mail.json"
ACCENT = "#c2410c"
# the header image of every e-mail (job DT): the three-bar Stack19 mark, a static file on OUR OWN domain (apps/web/public/brand): the same address for every recipient, so it identifies nobody; no third party, no
# tracking pixel. EMAIL_LOGO_URL overrides it (staging).
LOGO_URL = os.environ.get("EMAIL_LOGO_URL", "https://stack19.com/brand/stack19-mark-email.png")


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    body: str = field(repr=False)
    # a simple HTML version of the same words (optional; the plain text is always there)
    html: str | None = field(default=None, repr=False)
    # where a reply goes when it is not the app's own address (a "Talk to us" message). Personal: never in a repr or a log
    reply_to: str | None = field(default=None, repr=False)
    # makes a retry of the same reminder harmless at the provider (optional)
    idempotency_key: str | None = None
    # a person's name to show before the sender address ("Gowtham from Stack19"); None = the app's own "Stack19"
    from_name: str | None = None
    # files to send along: (name, bytes). Never logged.
    attachments: tuple[tuple[str, bytes], ...] = field(default=(), repr=False)


class EmailSender(Protocol):
    name: str

    def send(self, message: Email) -> bool: ...


class FakeEmailSender:
    """Sends nothing. Keeps what it was asked to send (tests, a local look)."""

    name = "fake"

    def __init__(self) -> None:
        self.sent: list[Email] = []

    def send(self, message: Email) -> bool:
        self.sent.append(message)
        logger.info("billing e-mail (fake): one reminder not sent anywhere")   # no address, no text in the log
        return True


def build_sender(name: str, api_key: str | None = None, mail_from: str | None = None, reply_to: str | None = None, *, blocked: Callable[[str], bool] | None = None) -> EmailSender:
    """BILLING_EMAIL_SENDER: `fake` (sends nothing) or `resend` (Resend's HTTP API; needs RESEND_API_KEY, which comes from Secret Manager and is never logged, and MAIL_FROM). Anything else stops the process at start."""
    if name == "fake":
        return FakeEmailSender()
    if name == "resend":
        if not api_key or not mail_from:
            raise ValueError("BILLING_EMAIL_SENDER=resend needs RESEND_API_KEY and MAIL_FROM")
        from app.billing.resend_sender import ResendEmailSender

        return ResendEmailSender(api_key, mail_from, reply_to, blocked=blocked)
    raise ValueError("BILLING_EMAIL_SENDER must be 'fake' or 'resend'")


def compose(business: str, day: int, delete_on: str, to: str, key: str | None = None) -> Email:
    """The fixed words of each reminder (English; Telugu, Hindi and Kannada come with the review of the other wording). The business's name is data and is only ever put between the lines."""
    deletes = f"Your data will be kept until {delete_on} and then deleted."
    if day == 1:
        subject = "Your workspace is now read-only"
        lead = "Your trial or plan has ended, so your workspace is now read-only."
    elif day == 83:
        subject = "Your data will be deleted in 7 days"
        lead = "Your workspace is still read-only and its data will be deleted in 7 days."
    else:
        subject = f"Your workspace has been read-only for {day} days"
        lead = f"Your workspace has been read-only for {day} days."
    body = (
        f"{lead}\n\nWorkspace: {business}\n\nYou can still sign in, look at everything and export your data. Sending messages, the AI and calls are paused, and nothing can be changed.\n"
        f"{deletes}\n\nTo carry on, choose a plan in the app under Plan. If you want your data, export it before {delete_on}.\n"
    )
    return Email(to=to, subject=subject, body=body, idempotency_key=key)


@lru_cache(maxsize=1)
def _texts() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(MAIL_DATA.read_text(encoding="utf-8"))
    return loaded


def mail_language(value: object) -> str:
    """The language of an e-mail: the workspace's own when we have words for it (English, Telugu, Hindi), else English."""
    return str(value) if value in MAIL_LANGUAGES else "en"


def _fill(text: str, **values: str) -> str:
    # one pass over the template: a value (a business name with braces, say) is never read again as a placeholder
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), m.group(0)), text)


def to_html(lines: list[str], signoff: str) -> str:
    """The same words as simple HTML: the three-bar mark (our own static image) and the name, paragraphs, the brand colour. No third party and no tracking pixel."""
    paragraphs = "".join(f'<p style="margin:0 0 14px 0;font-size:15px;line-height:22px;">{html.escape(line)}</p>' for line in lines)
    return (
        '<!doctype html><html><body style="margin:0;padding:24px 12px;background:#faf7f2;"><div style="max-width:480px;margin:0 auto;background:#ffffff;border:1px solid #eadfd3;border-radius:12px;'
        f'padding:24px 28px;font-family:Arial,Helvetica,sans-serif;color:#1c1917;"><div style="margin-bottom:16px;"><img src="{html.escape(LOGO_URL)}" width="36" height="36" alt="" style="vertical-align:middle;border:0;"> <span style="font-size:20px;font-weight:bold;color:{ACCENT};vertical-align:middle;margin-left:8px;">Stack19</span></div>{paragraphs}'
        f'<p style="margin:18px 0 0 0;font-size:15px;line-height:22px;">{html.escape(signoff)}</p></div></body></html>'
    )


def _compose(kind: str, business: str, to: str, language: str, key: str, **values: str) -> Email:
    texts = _texts()
    lang = mail_language(language)
    section = texts[kind]
    lines = [_fill(line, business=business, **values) for line in section["lines"][lang]]
    signoff = texts["signoff"][lang]
    subject = _fill(section["subject"][lang], **values)
    return Email(to=to, subject=subject, body="\n\n".join([*lines, signoff]) + "\n", html=to_html(lines, signoff), idempotency_key=key)


def compose_pending(business: str, day: int, to: str, language: str = "en", tenant_id: str = "") -> Email:
    """The reminder to a workspace that chose a plan but has not connected WhatsApp (job DM, owner decision 25 Oct 2026): nothing is charged and the trial has not begun; it begins the day WhatsApp is connected."""
    return _compose("pending", business, to, language, f"pending-{tenant_id}-{day}-{to}", day=str(day))


def compose_trial(business: str, day: int, to: str, language: str = "en", tenant_id: str = "") -> Email:
    """The reminder on day 11 and day 13 of the 14-day trial: how many days are left, that the plan then starts, and where to look or cancel."""
    left = {11: "3", 13: "1"}[day]
    words = _texts()["trial"]["days_left"][mail_language(language)][left]
    return _compose("trial", business, to, language, f"trial-{tenant_id}-{day}-{to}", days_left=words)


class BillingMailRepository(Protocol):
    def reminders_due(self, token: str, limit: int) -> list[dict[str, Any]]: ...
    def mark(self, token: str, tenant_id: uuid.UUID, day: int) -> None: ...


class PendingMailRepository(Protocol):
    def pending_due(self, token: str, limit: int) -> list[dict[str, Any]]: ...
    def pending_mark(self, token: str, tenant_id: uuid.UUID, day: int) -> None: ...


class TrialMailRepository(Protocol):
    def trial_due(self, token: str, limit: int) -> list[dict[str, Any]]: ...
    def trial_mark(self, token: str, tenant_id: uuid.UUID, day: int) -> None: ...


class PostgrestBillingMailRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: httpx.Client | None = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, {}, client=client)

    def close(self) -> None:
        self._rpc.close()

    def reminders_due(self, token: str, limit: int) -> list[dict[str, Any]]:
        return self._rpc.array(token, "scheduler_billing_reminders_due", {"p_limit": limit})

    def mail_failed(self, token: str, kind: str, tenant_id: uuid.UUID, ref: uuid.UUID, sent: int) -> dict[str, Any]:
        """This mail could not be sent or marked: it waits before it is offered again (app/claim_waits.py)."""
        return self._rpc.object(token, "scheduler_mail_failed", {"p_kind": kind, "p_tenant_id": str(tenant_id), "p_ref": str(ref), "p_sent": sent})

    def mark(self, token: str, tenant_id: uuid.UUID, day: int) -> None:
        self._rpc.object(token, "scheduler_billing_reminder_mark", {"p_tenant_id": str(tenant_id), "p_day": day})

    def pending_due(self, token: str, limit: int) -> list[dict[str, Any]]:
        return self._rpc.array(token, "scheduler_billing_pending_due", {"p_limit": limit})

    def pending_mark(self, token: str, tenant_id: uuid.UUID, day: int) -> None:
        self._rpc.object(token, "scheduler_billing_pending_mark", {"p_tenant_id": str(tenant_id), "p_day": day})

    def receipts_due(self, token: str, limit: int) -> list[dict[str, Any]]:
        return self._rpc.array(token, "scheduler_receipts_due", {"p_limit": limit})

    def receipt_invoice(self, token: str, tenant_id: uuid.UUID, number: str) -> dict[str, Any]:
        return self._rpc.object(token, "scheduler_receipt_invoice", {"p_tenant_id": str(tenant_id), "p_number": number})

    def receipt_mark(self, token: str, tenant_id: uuid.UUID, number: str) -> None:
        self._rpc.object(token, "scheduler_receipt_mark", {"p_tenant_id": str(tenant_id), "p_number": number})

    def trial_due(self, token: str, limit: int) -> list[dict[str, Any]]:
        return self._rpc.array(token, "scheduler_billing_trial_due", {"p_limit": limit})

    def trial_mark(self, token: str, tenant_id: uuid.UUID, day: int) -> None:
        self._rpc.object(token, "scheduler_billing_trial_mark", {"p_tenant_id": str(tenant_id), "p_day": day})


class BillingReminders:
    """One pass of the worker: the reminders that are due, sent and marked."""

    def __init__(self, repository: BillingMailRepository, sender: EmailSender, *, limit: int = 50) -> None:
        self._repo, self._sender, self._limit = repository, sender, limit

    def run(self, token: str) -> int:
        sent = 0
        for item in self._repo.reminders_due(token, self._limit):
            try:
                tenant = uuid.UUID(str(item["tenant_id"]))
                day = int(item["day"])
                if day not in DAYS:
                    raise ValueError("unexpected reminder day")
                name = str(item.get("tenant_name") or "your workspace")
                delete_on = str(item["delete_on"])
            except (KeyError, ValueError):
                logger.error("billing reminders: an unexpected item was skipped")
                continue
            if mail_owners(self._repo, token, "mail_lapse", tenant, item, partial(self._send, name, day, delete_on, tenant), partial(self._repo.mark, token, tenant, day)):
                sent += 1
        return sent

    def _send(self, name: str, day: int, delete_on: str, tenant: uuid.UUID, address: str) -> bool:
        return self._sender.send(compose(name, day, delete_on, address, f"lapse-{tenant}-{day}-{address}"))


class PendingReminders:
    """One pass of the worker: the reminders to workspaces still waiting for WhatsApp (30, 60 and 90 days after the plan was chosen), sent and marked like the others."""

    def __init__(self, repository: PendingMailRepository, sender: EmailSender, *, limit: int = 50) -> None:
        self._repo, self._sender, self._limit = repository, sender, limit

    def run(self, token: str) -> int:
        """The reminders to workspaces still waiting for WhatsApp (30, 60 and 90 days after the plan was chosen), sent and marked like the others."""
        sent = 0
        for item in self._repo.pending_due(token, self._limit):
            try:
                tenant = uuid.UUID(str(item["tenant_id"]))
                day = int(item["day"])
                if day not in PENDING_DAYS:
                    raise ValueError("unexpected reminder day")
                name = str(item.get("tenant_name") or "your workspace")
                language = str(item.get("language") or "en")
            except (KeyError, ValueError):
                logger.error("billing pending reminders: an unexpected item was skipped")
                continue
            if mail_owners(self._repo, token, "mail_pending", tenant, item, partial(self._send, name, day, language, tenant), partial(self._repo.pending_mark, token, tenant, day)):
                sent += 1
        return sent

    def _send(self, name: str, day: int, language: str, tenant: uuid.UUID, address: str) -> bool:
        return self._sender.send(compose_pending(name, day, address, language, str(tenant)))


class TrialReminders:
    """One pass of the worker: the reminders on day 11 and day 13 of the trial, sent and marked like the others (a failed send is not marked)."""

    def __init__(self, repository: TrialMailRepository, sender: EmailSender, *, limit: int = 50) -> None:
        self._repo, self._sender, self._limit = repository, sender, limit

    def run(self, token: str) -> int:
        sent = 0
        for item in self._repo.trial_due(token, self._limit):
            try:
                tenant = uuid.UUID(str(item["tenant_id"]))
                day = int(item["day"])
                if day not in TRIAL_DAYS:
                    raise ValueError("unexpected reminder day")
                name = str(item.get("tenant_name") or "your workspace")
                language = str(item.get("language") or "en")
            except (KeyError, ValueError):
                logger.error("billing trial reminders: an unexpected item was skipped")
                continue
            if mail_owners(self._repo, token, "mail_trial", tenant, item, partial(self._send, name, day, language, tenant), partial(self._repo.trial_mark, token, tenant, day)):
                sent += 1
        return sent

    def _send(self, name: str, day: int, language: str, tenant: uuid.UUID, address: str) -> bool:
        return self._sender.send(compose_trial(name, day, address, language, str(tenant)))


# ---------------------------------------------------------------------------------------------------------------- number renewal notices (31 Dec 2026, part 3)
NUMBER_KINDS = ("due_7d", "due_2d", "grace", "held", "release_3d", "release_1d", "stopped")


def compose_number(kind: str, business: str, last4: str, date: str, price_paise: int, to: str, language: str = "en", key: str = "") -> Email:
    """One renewal notice: the number's last four digits, the date that matters for this kind, the monthly price. No customer data."""
    texts = _texts()["number"]
    lang = mail_language(language)
    price = f"₹{price_paise // 100:,}" if price_paise % 100 == 0 else f"₹{price_paise / 100:,.2f}"
    values = {"business": business, "last4": last4, "date": date, "price": price}
    lines = [_fill(line, **values) for line in texts["lines"][kind][lang]]
    signoff = _texts()["signoff"][lang]
    return Email(to=to, subject=_fill(texts["subject"][kind][lang], **values), body="\n\n".join([*lines, signoff]) + "\n", html=to_html(lines, signoff), idempotency_key=key)


class NumberNoticeRepository(Protocol):
    def number_notices_due(self, token: str, limit: int) -> list[dict[str, Any]]: ...
    def number_notice_mark(self, token: str, number_id: uuid.UUID, kind: str, for_until: str) -> None: ...
    def mail_failed(self, token: str, kind: str, tenant_id: uuid.UUID, ref: uuid.UUID, sent: int) -> dict[str, Any]: ...


class PostgrestNumberNoticeRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: httpx.Client | None = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, client=client)

    def close(self) -> None:
        self._rpc.close()

    def number_notices_due(self, token: str, limit: int) -> list[dict[str, Any]]:
        return self._rpc.array(token, "scheduler_number_notices_due", {"p_limit": limit})

    def number_notice_mark(self, token: str, number_id: uuid.UUID, kind: str, for_until: str) -> None:
        self._rpc.object(token, "scheduler_number_notice_mark", {"p_number_id": str(number_id), "p_kind": kind, "p_for_until": for_until})

    def mail_failed(self, token: str, kind: str, tenant_id: uuid.UUID, ref: uuid.UUID, sent: int) -> dict[str, Any]:
        return self._rpc.object(token, "scheduler_mail_failed", {"p_kind": kind, "p_tenant_id": str(tenant_id), "p_ref": str(ref), "p_sent": sent})


class NumberNotices:
    """One pass of the worker: the renewal notices that are due (7 and 2 days before, held, 3 days and 1 day before a release, the stop confirmation), sent to the
    Owners and marked like the other mails (a failed send is not marked; it waits and retries). The database says nothing is due while rent is off."""

    def __init__(self, repository: NumberNoticeRepository, sender: EmailSender, *, limit: int = 50) -> None:
        self._repo, self._sender, self._limit = repository, sender, limit

    def run(self, token: str) -> int:
        sent = 0
        for item in self._repo.number_notices_due(token, self._limit):
            try:
                tenant = uuid.UUID(str(item["tenant_id"]))
                number_id = uuid.UUID(str(item["phone_number_id"]))
                kind = str(item["kind"])
                if kind not in NUMBER_KINDS:
                    raise ValueError("unexpected notice kind")
                for_until = str(item["for_until"])
                date = str((item.get("release_on") if kind in ("held", "release_3d", "release_1d") else item.get("grace_until_on") if kind == "grace" else item.get("paid_until_on")) or "")
                last4 = str(item.get("last4") or "")
                price = int(item.get("price_paise") or 0)
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) or not re.fullmatch(r"\d{4}", last4):
                    raise ValueError("unexpected notice values")
                name = str(item.get("tenant_name") or "your workspace")
                language = str(item.get("language") or "en")
            except (KeyError, ValueError, TypeError):
                logger.error("number notices: an unexpected item was skipped")
                continue
            send = partial(self._send, kind, name, last4, date, price, language, f"num-{number_id}-{kind}-{for_until}")
            if mail_owners(self._repo, token, "mail_number", tenant, item, send, partial(self._repo.number_notice_mark, token, number_id, kind, for_until)):
                sent += 1
        return sent

    def _send(self, kind: str, name: str, last4: str, date: str, price: int, language: str, key: str, address: str) -> bool:
        return self._sender.send(compose_number(kind, name, last4, date, price, address, language, f"{key}-{address}"[:200]))
