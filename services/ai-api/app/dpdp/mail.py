"""The e-mails of the DPDP doors (job DQ part 4): the grievance goes to the privacy inbox and is acknowledged to the person, a waitlist entry goes to the hello inbox, and a workspace about to be erased is warned
48 hours before. Plain text plus simple HTML, through the one e-mail sender of the app (fake in tests and locally, Resend on staging). The inbox addresses come from the environment (PRIVACY_EMAIL, HELLO_EMAIL), never from code.

Every send is marked only after it went; a failed send waits and is offered again (app/claim_waits.py). A grievance's words go ONLY to the privacy inbox (the person is told the reference, the date and nothing else)."""

from __future__ import annotations

import json
import logging
import re
import unicodedata
import uuid
from collections.abc import Callable
from functools import lru_cache, partial
from pathlib import Path
from typing import Any

from app.billing.mail import Email, EmailSender, mail_language, to_html
from app.claim_waits import mail_owners, put_back
from app.dpdp.repository import DpdpRepository
from app.integrations.ratelimit import SlidingWindow
from app.tenancy.repository import RepositoryError, TokenRejected

logger = logging.getLogger("app.dpdp.mail")
DATA = Path(__file__).resolve().parent / "data" / "mail.json"
PERSON_LANGUAGES = ("en", "te", "hi", "kn")
ANSWER_DAYS = 30


@lru_cache(maxsize=1)
def _texts() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(DATA.read_text(encoding="utf-8"))
    return loaded


def _fill(text: str, **values: str) -> str:
    out = text
    for key, value in values.items():
        out = out.replace("{" + key + "}", value)
    return out


def _lang(value: object) -> str:
    return str(value) if value in PERSON_LANGUAGES else "en"


def _compose(section: str, to: str, language: str, key: str, **values: str) -> Email:
    texts = _texts()
    lang = _lang(language)
    block = texts[section]
    subjects = block["subject"]
    lines_by_lang = block["lines"]
    lang = lang if lang in lines_by_lang else "en"
    lines = [_fill(line, **values) for line in lines_by_lang[lang]]
    signoff = texts["signoff"][lang]
    return Email(to=to, subject=_fill(subjects[lang], **values), body="\n\n".join([*lines, signoff]) + "\n", html=to_html(lines, signoff), idempotency_key=key)


def compose_grievance_ack(item: dict[str, Any], to: str) -> Email:
    return _compose("grievance_ack", to, str(item.get("language") or "en"), f"grievance-ack-{item['id']}", reference=str(item["reference"]), due=str(item["due_on"]), days=str(ANSWER_DAYS))


def compose_grievance_inbox(item: dict[str, Any], to: str) -> Email:
    lines = [
        f"Reference: {item['reference']}",
        f"Kind: {item['kind']}",
        f"Received: {item['received_at']}   Answer due: {item['due_on']}",
        f"Name: {item['name']}",
        f"Contact: {item['contact']}",
        f"Language: {item.get('language') or '-'}",
        "",
        str(item.get("details") or "(no details)"),
    ]
    body = "\n".join(lines)
    html_lines = [line for line in lines if line]
    return Email(to=to, subject=f"Privacy request {item['reference']} ({item['kind']})", body=body + "\n", html=to_html(html_lines, "Stack19 privacy desk"), idempotency_key=f"grievance-inbox-{item['id']}")


def compose_waitlist_inbox(item: dict[str, Any], to: str) -> Email:
    """The hello inbox is told THAT someone joined, never WHO (owner decision 11 Nov 2026): no name, phone, e-mail, town or business type. The entry is read in the database by the operator; it is removed on request with app.operator_delete_waitlist_entry."""
    lines = ["A new waitlist entry has arrived.", "This e-mail holds nothing about the person. The operator reads the entry in the database."]
    return Email(to=to, subject="New waitlist entry", body="\n".join(lines) + "\n", html=to_html(lines, "Stack19 waitlist"), idempotency_key=f"waitlist-{item['id']}")


def compose_lapse_warning(business: str, erase_on: str, to: str, language: str = "en", tenant_id: str = "") -> Email:
    return _compose("lapse_warning", to, mail_language(language), f"lapse-warning-{tenant_id}-{erase_on}-{to}", business=business, date=erase_on)


_TAG = re.compile(r"<[^<>]{0,300}>")
_LINK = re.compile(r"(?i)(?:\b[a-z][a-z0-9+.-]{1,20}://|\bwww\.|\b(?:mailto|tel|javascript|data):)\S*")
_DOT_IN_ADDRESS = re.compile(r"(?<=[A-Za-z0-9])\.(?=[A-Za-z]{2,}(?![A-Za-z]))")
_REPLY_ADDRESS = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,62}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,62}[A-Za-z0-9])?)+")
_DIRECTION_MARKS = {chr(c) for c in (*range(0x202A, 0x202F), *range(0x2066, 0x206A))}


def _typed(value: object, limit: int) -> str:
    """What a stranger typed, made safe for ONE line of a plain-text e-mail: no control or line characters (the joiners Indian scripts need stay), no tags, no clickable link or web address, capped."""
    text = "".join(" " if unicodedata.category(ch) in ("Cc", "Zl", "Zp") or ch in _DIRECTION_MARKS else ch for ch in str(value or "")[: limit * 4])
    text = _LINK.sub("[link removed]", _TAG.sub(" ", text)).replace("<", " ").replace(">", " ")
    text = _DOT_IN_ADDRESS.sub("[.]", text)
    return " ".join(text.split())[:limit] or "-"


def compose_contact_inbox(item: dict[str, Any], to: str) -> Email:
    """A "Talk to us" message to our own hello inbox, with who wrote (owner decision 7 Dec 2026: so the call back can be made from a phone). Plain text only; the subject holds the reference and nothing
    typed by the person; a reply goes to them only when their address is a plain valid one. The stored record is not changed."""
    reference = str(item["reference"])
    address = str(item.get("email") or "").strip()
    valid = len(address) <= 200 and _REPLY_ADDRESS.fullmatch(address) is not None
    phone = re.sub(r"[^0-9+() -]", "", str(item.get("phone") or ""))[:30].strip()
    lines = [
        f"A new \"Talk to us\" message has arrived: {reference}.",
        "",
        f"Name: {_typed(item.get('name'), 120)}",
        f"Phone: {phone or '-'}",
        f"E-mail: {address if valid else _typed(address, 200)}",
        f"Kind of business: {_typed(item.get('business_kind'), 80)}",
        f"Their question: {_typed(item.get('sells'), 300)}",
        f"Good time: {_typed(item.get('good_time'), 80)}",
        f"Ticked \"Yes, call me about this\": {'yes' if item.get('call_ok') is True else 'no'}",
        "",
        "The lines above were typed by the person on the website. Delete this e-mail within 12 months.",
    ]
    return Email(to=to, subject=f"New message {reference}", body="\n".join(lines) + "\n", reply_to=address if valid else None, idempotency_key=f"contact-{item['id']}")


class IntakeMail:
    """One pass of the worker: e-mail what the two public doors stored."""

    def __init__(self, repository: DpdpRepository, sender: EmailSender, privacy_inbox: str | None, hello_inbox: str | None, *, limit: int = 20) -> None:
        self._repo, self._sender, self._privacy, self._hello, self._limit = repository, sender, privacy_inbox, hello_inbox, limit

    def run(self, token: str) -> int:
        sent = 0
        offered = self._repo.intake_due(token, self._limit)
        for item in offered.get("grievances") or []:
            try:
                item_id = uuid.UUID(str(item["id"]))
                if item.get("need_inbox") and self._privacy:
                    sent += self._one(token, "mail_grievance", item, item_id, self._privacy, compose_grievance_inbox, partial(self._repo.intake_mark, token, "grievance", item_id, "inbox"), item.get("inbox_sent"))
                if item.get("need_ack") and "@" in str(item.get("contact")):
                    sent += self._one(token, "mail_grievance_ack", item, item_id, str(item["contact"]), compose_grievance_ack, partial(self._repo.intake_mark, token, "grievance", item_id, "ack"), item.get("ack_sent"))
            except (KeyError, ValueError):
                logger.error("dpdp mail: an unexpected grievance item was skipped")
        for item in offered.get("waitlist") or []:
            try:
                item_id = uuid.UUID(str(item["id"]))
                if self._hello:
                    sent += self._one(token, "mail_waitlist", item, item_id, self._hello, compose_waitlist_inbox, partial(self._repo.intake_mark, token, "waitlist", item_id, "inbox"), item.get("sent"))
            except (KeyError, ValueError):
                logger.error("dpdp mail: an unexpected waitlist item was skipped")
        for item in self._repo.contact_due(token, self._limit):
            try:
                item_id = uuid.UUID(str(item["id"]))
                if self._hello:
                    sent += self._one(token, "mail_contact", item, item_id, self._hello, compose_contact_inbox, partial(self._repo.contact_mark, token, item_id), item.get("sent"))
            except (KeyError, ValueError):
                logger.error("dpdp mail: an unexpected contact item was skipped")
        return sent

    def _one(self, token: str, kind: str, item: dict[str, Any], item_id: uuid.UUID, to: str, compose: Callable[[dict[str, Any], str], Email], mark: Callable[[], None], sent: Any) -> int:
        """One mail and its mark. A failure waits (app/claim_waits.py), so it does not hold the place of the next one: an address nobody can write to, typed into a public form, stopped the mails of everybody."""
        row = {"emails": [to], "wait_ref": str(item_id), "sent": sent}
        return int(mail_owners(self._repo, token, kind, None, row, lambda address: self._sender.send(compose(item, address)), mark))


class LapseErasure:
    """One pass of the worker: warn the Owners of a lapsed workspace 48 hours before its erasure, then (the database re-checks everything) erase it. A workspace with no Owner address is never marked warned, so it is never erased."""

    def __init__(self, repository: DpdpRepository, sender: EmailSender, *, limit: int = 20) -> None:
        self._repo, self._sender, self._limit = repository, sender, limit
        self.warned = 0
        self.erased = 0

    def run(self, token: str) -> int:
        due = self._repo.lapse_due(token, self._limit)
        done = 0
        for item in due.get("warn") or []:
            try:
                tenant = uuid.UUID(str(item["tenant_id"]))
                erase_on = str(item["erase_on"])
                words = partial(self._warning, item, tenant, erase_on)
                # marked only when EVERY owner's mail went, however many tries it takes: the mark is what allows the erasure
                if mail_owners(self._repo, token, "mail_erasure", tenant, item, words, partial(self._repo.lapse_warned, token, tenant), all_of_them=True):
                    self.warned += 1
                    done += 1
            except (KeyError, ValueError):
                logger.error("lapse erasure: an unexpected warning item was skipped")
        for item in due.get("erase") or []:
            try:
                tenant = uuid.UUID(str(item["tenant_id"]))
                self._repo.lapse_erase(token, tenant)
                self.erased += 1
                done += 1
            except (KeyError, ValueError):
                logger.error("lapse erasure: an unexpected erase item was skipped")
            except TokenRejected:
                raise
            except RepositoryError:
                logger.error("lapse erasure: the database refused an erasure")   # not erased; offered again only if it is still due
                put_back(self._repo, token, "lapse_erase", tenant)
        return done

    def _warning(self, item: dict[str, Any], tenant: uuid.UUID, erase_on: str, address: str) -> bool:
        return self._sender.send(compose_lapse_warning(str(item.get("tenant_name") or "your workspace"), erase_on, address, str(item.get("language") or "en"), str(tenant)))


class DpdpJobs:
    """The worker's DPDP steps in one place: the intake e-mails, the lapse warnings and erasures, and (once an hour) the purge of old logs."""

    def __init__(self, intake: IntakeMail | None, lapse: LapseErasure | None, repository: DpdpRepository, *, purge_window: SlidingWindow | None = None) -> None:
        self._intake, self._lapse, self._repo = intake, lapse, repository
        self._purge_window = purge_window or SlidingWindow(1, 3600.0)

    def run(self, token: str) -> None:
        if self._intake is not None:
            self._intake.run(token)
        if self._lapse is not None:
            self._lapse.run(token)
        if self._purge_window.allow("purge"):
            counts = self._repo.purge_logs(token)
            if any(int(v) for v in counts.values()):
                logger.info("dpdp purge: audit_events=%s public_grievances=%s waitlist=%s contact_requests=%s", counts.get("audit_events"), counts.get("public_grievances"), counts.get("waitlist"), counts.get("contact_requests"))
