"""The e-mail to the Owner when support asks to look (16 Dec 2026; migration 998230; SUPPORT_ASK_EMAIL): one mail per Owner address, marked only when every send went, nothing for a request with no confirmed address."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

from app.billing.mail import Email
from app.support_visits.mail import SupportAskMails, compose, link
from app.tenancy.repository import RepositoryError

TENANT = uuid.UUID(int=0xA)
REQ = uuid.UUID(int=0xB)
ITEM: dict[str, Any] = {"id": str(REQ), "tenant_id": str(TENANT), "tenant_name": "Neelambari Silks", "reason": "Look at why the number is not ringing", "requested_at": "2026-12-16T10:00:00+00:00", "expires_at": "2026-12-17T10:00:00+00:00", "emails": ["owner@example.test"]}


class Repo:
    def __init__(self, items: list[dict[str, Any]]) -> None:
        self.items = items
        self.marked: list[uuid.UUID] = []

    def support_asks_due(self, token: str, limit: int) -> list[dict[str, Any]]:
        return self.items

    def support_ask_mark(self, token: str, request_id: uuid.UUID) -> None:
        self.marked.append(request_id)


class Sender:
    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.sent: list[Email] = []

    def send(self, email: Email) -> bool:
        self.sent.append(email)
        return bool(self.ok)


def test_the_mail_says_who_asks_why_and_how_to_answer_and_nothing_more() -> None:
    mail = compose(ITEM, "owner@example.test", "https://app.stack19.com")
    assert mail.to == "owner@example.test" and mail.subject == "Stack19 support asks to look at your account"
    for words in ("Neelambari Silks", "Look at why the number is not ringing", "Allow", "Not now", "30 minutes", f"https://app.stack19.com/app/tenants/{TENANT}"):
        assert words in mail.body, words
    assert mail.html is not None and "Look at why the number is not ringing" in mail.html
    assert "@" not in mail.body and "+91" not in mail.body, "no address and no phone number in the words"
    assert mail.idempotency_key and mail.idempotency_key.startswith(f"support-ask:{TENANT}:")
    assert compose(ITEM, "other@example.test", "https://app.stack19.com").idempotency_key != mail.idempotency_key, "each Owner address is its own message"


def test_no_link_without_an_https_base_and_a_reason_is_cut_and_flattened() -> None:
    assert link(None, TENANT) is None and link("http://x", TENANT) is None and link("https://app.stack19.com/", TENANT) == f"https://app.stack19.com/app/tenants/{TENANT}"
    plain = compose({**ITEM, "reason": "line one\n\n   line two " + "x" * 400}, "o@example.test", None)
    assert "Answer here" not in plain.body and "line one line two" in plain.body and "x" * 301 not in plain.body


def test_every_owner_address_gets_it_and_the_request_is_marked_once_all_went() -> None:
    repo, sender = Repo([{**ITEM, "emails": ["a@example.test", "b@example.test", 5, "nope"]}]), Sender()
    assert SupportAskMails(repo, sender, "https://app.stack19.com").run("tok") == 1  # type: ignore[arg-type]
    assert [m.to for m in sender.sent] == ["a@example.test", "b@example.test"] and repo.marked == [REQ]


def test_a_failed_send_is_not_marked_and_no_address_sends_nothing() -> None:
    repo, sender = Repo([ITEM]), Sender(ok=False)
    assert SupportAskMails(repo, sender, None).run("tok") == 0 and repo.marked == []  # type: ignore[arg-type]
    repo, sender = Repo([{**ITEM, "emails": []}]), Sender()
    assert SupportAskMails(repo, sender, None).run("tok") == 0 and sender.sent == [] and repo.marked == []  # type: ignore[arg-type]


def test_a_request_that_cannot_be_mailed_waits_and_the_next_one_goes() -> None:
    waits: list[tuple[str, uuid.UUID, uuid.UUID, int]] = []

    class Waits(Repo):
        def mail_failed(self, token: str, kind: str, tenant_id: uuid.UUID, ref: uuid.UUID, sent: int) -> dict[str, Any]:
            waits.append((kind, tenant_id, ref, sent))
            return {"tries": 1}

        def support_ask_mark(self, token: str, request_id: uuid.UUID) -> None:
            if request_id == third:
                raise RepositoryError("down")
            super().support_ask_mark(token, request_id)

    other, third = uuid.UUID(int=0xC), uuid.UUID(int=0xD)
    repo, sender = Waits([{**ITEM, "emails": []}, {**ITEM, "id": str(third)}, {**ITEM, "id": str(other)}]), Sender()
    assert SupportAskMails(repo, sender, None).run("tok") == 1 and repo.marked == [other]  # type: ignore[arg-type]
    assert waits == [("mail_support", TENANT, REQ, 0), ("mail_support", TENANT, third, 2)], "nobody has the first; the second went out and only its mark is missing"


def test_a_broken_item_is_skipped_and_a_database_failure_is_not_hidden() -> None:
    repo, sender = Repo([{"emails": ["a@example.test"]}, ITEM]), Sender()
    assert SupportAskMails(repo, sender, None).run("tok") == 1 and repo.marked == [REQ]  # type: ignore[arg-type]

    class Down(Repo):
        def support_asks_due(self, token: str, limit: int) -> list[dict[str, Any]]:
            raise RepositoryError("x")

    try:
        SupportAskMails(Down([]), Sender(), None).run("tok")  # type: ignore[arg-type]
    except RepositoryError:
        return
    raise AssertionError("a database failure must reach the worker")
