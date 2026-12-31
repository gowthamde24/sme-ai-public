# ruff: noqa: E501
"""Number renewal notices (31 Dec 2026, part 3): the worker sends what the database says is due, to every Owner, then marks it; a failed send is not marked."""

from __future__ import annotations

import uuid
from typing import Any

from app.billing.mail import Email, NumberNotices, compose_number

TENANT = uuid.UUID(int=0x501)
NUMBER = uuid.UUID(int=0x502)


class Sender:
    name = "fake"

    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.sent: list[Email] = []

    def send(self, message: Email) -> bool:
        self.sent.append(message)
        return self.ok


class Repo:
    def __init__(self, items: list[dict[str, Any]]) -> None:
        self.items = items
        self.marked: list[tuple[uuid.UUID, str, str]] = []
        self.failed: list[tuple[str, int]] = []

    def number_notices_due(self, token: str, limit: int) -> list[dict[str, Any]]:
        return self.items

    def number_notice_mark(self, token: str, number_id: uuid.UUID, kind: str, for_until: str) -> None:
        self.marked.append((number_id, kind, for_until))

    def mail_failed(self, token: str, kind: str, tenant_id: uuid.UUID, ref: uuid.UUID, sent: int) -> dict[str, Any]:
        self.failed.append((kind, sent))
        return {"tries": 1}


def item(kind: str, **over: Any) -> dict[str, Any]:
    return {"tenant_id": str(TENANT), "tenant_name": "Sri Ganesh Pavers", "phone_number_id": str(NUMBER), "kind": kind, "for_until": "2027-01-30T10:00:00+00:00",
            "last4": "0501", "paid_until_on": "2027-01-30", "release_on": "2027-02-28", "grace_until_on": "2027-02-02", "price_paise": 49900, "language": "en",
            "emails": ["owner@shop.test", "partner@shop.test"], "wait_ref": str(uuid.UUID(int=9)), "sent": 0} | over


def test_a_due_notice_goes_to_every_owner_with_date_and_price_then_is_marked() -> None:
    repo, sender = Repo([item("due_7d")]), Sender()
    assert NumberNotices(repo, sender).run("tok") == 1
    assert [m.to for m in sender.sent] == ["owner@shop.test", "partner@shop.test"]
    assert "2027-01-30" in sender.sent[0].body and "₹499" in sender.sent[0].body and "0501" in sender.sent[0].subject
    assert repo.marked == [(NUMBER, "due_7d", "2027-01-30T10:00:00+00:00")]


def test_the_release_warnings_carry_the_release_date() -> None:
    for kind in ("held", "release_3d", "release_1d"):
        sender = Sender()
        NumberNotices(Repo([item(kind)]), sender).run("tok")
        assert "2027-02-28" in sender.sent[0].body, kind
    assert "Last warning" in compose_number("release_1d", "X", "0501", "2027-02-28", 49900, "a@b.test").subject


def test_a_failed_send_is_not_marked_and_waits() -> None:
    repo, sender = Repo([item("due_2d")]), Sender(ok=False)
    assert NumberNotices(repo, sender).run("tok") == 0
    assert repo.marked == [] and repo.failed and repo.failed[0][0] == "mail_number"


def test_an_odd_item_is_skipped() -> None:
    repo, sender = Repo([item("anything"), item("due_7d", last4="+91804"), item("due_7d", paid_until_on="tomorrow")]), Sender()
    assert NumberNotices(repo, sender).run("tok") == 0 and sender.sent == []


def test_every_kind_has_words_in_every_mail_language() -> None:
    for kind in ("due_7d", "due_2d", "grace", "held", "release_3d", "release_1d", "stopped"):
        for lang in ("en", "te", "hi"):
            m = compose_number(kind, "Shop", "0501", "2027-01-30", 49900, "a@b.test", lang)
            assert "{" not in m.subject and "{" not in m.body and "0501" in m.body, (kind, lang)


def test_the_grace_mail_carries_the_last_day_of_grace_and_no_button_names() -> None:
    sender = Sender()
    NumberNotices(Repo([item("grace")]), sender).run("tok")
    assert "2027-02-02" in sender.sent[0].body
    for kind in ("due_7d", "due_2d", "grace", "held", "release_3d", "release_1d", "stopped"):
        for lang in ("en", "te", "hi"):
            m = compose_number(kind, "Shop", "0501", "2027-01-30", 49900, "a@b.test", lang)
            assert "Renew now" not in m.body and "Keep renewing" not in m.body and "in 2 days" not in m.subject, (kind, lang)
