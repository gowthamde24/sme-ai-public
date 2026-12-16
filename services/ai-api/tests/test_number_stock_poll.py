"""The worker's poll that tells an Owner once when mobile numbers are for sale again (16 Dec 2026; NUMBER_RENEWAL, off). Fakes only: VoiceLink is a list, the sender a list, nobody is called or charged."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

from app.billing.mail import Email
from app.numbers.stock_poll import EVERY_SECONDS, StockPoll, build_stock_poll, compose
from app.telephony.voicelink_api import VoicelinkError

A, B = uuid.UUID(int=0xA), uuid.UUID(int=0xB)


def item(tenant: uuid.UUID, emails: list[Any]) -> dict[str, Any]:
    return {"tenant_id": str(tenant), "tenant_name": "Neelambari Silks", "emails": emails}


class Repo:
    def __init__(self, waiting: list[dict[str, Any]]) -> None:
        self.waiting = waiting
        self.done_for: list[uuid.UUID] = []
        self.asked = 0

    def due(self, token: str) -> list[dict[str, Any]]:
        self.asked += 1
        return self.waiting

    def done(self, token: str, tenant_id: uuid.UUID) -> None:
        self.done_for.append(tenant_id)


class Api:
    def __init__(self, stock: list[Any] | Exception) -> None:
        self.stock = stock
        self.calls: list[dict[str, Any]] = []

    def available_dids(self, **kw: Any) -> list[Any]:
        self.calls.append(kw)
        if isinstance(self.stock, Exception):
            raise self.stock
        return self.stock


class Sender:
    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.sent: list[Email] = []

    def send(self, email: Email) -> bool:
        self.sent.append(email)
        return self.ok


def poll(repo: Repo, api: Api, sender: Sender, clock: list[float] | None = None) -> StockPoll:
    t = clock if clock is not None else [0.0]
    return StockPoll(repo, api, sender, "https://app.stack19.com", clock=lambda: t[0], today=lambda: "2026-12-16")  # type: ignore[arg-type]


def test_stock_back_tells_each_waiting_owner_once_and_turns_the_tick_off_only_after_the_mail_went() -> None:
    repo, api, sender = Repo([item(A, ["a@example.test", "a2@example.test"]), item(B, ["b@example.test"])]), Api([SimpleNamespace(number="+919876543210")]), Sender()
    assert poll(repo, api, sender).run("tok") == 2
    assert [m.to for m in sender.sent] == ["a@example.test", "a2@example.test", "b@example.test"] and repo.done_for == [A, B]
    assert api.calls == [{"did_type": 2, "per_page": 1}], "one read of one mobile number: nothing is locked or bought"
    body = sender.sent[0].body
    assert f"https://app.stack19.com/app/tenants/{A}/phone-number" in body and "+91" not in body and "₹" not in body, "no number and no price in the words"


def test_a_failed_send_keeps_the_tick_and_no_confirmed_address_sends_nothing() -> None:
    repo, sender = Repo([item(A, ["a@example.test"]), item(B, [])]), Sender(ok=False)
    assert poll(repo, Api([1]), sender).run("tok") == 0 and repo.done_for == [] and len(sender.sent) == 1


def test_no_stock_or_voicelink_down_tells_nobody_and_nobody_waiting_never_asks_voicelink() -> None:
    stocks: list[list[Any] | Exception] = [[], VoicelinkError("unavailable")]
    for stock in stocks:
        repo, api, sender = Repo([item(A, ["a@example.test"])]), Api(stock), Sender()
        assert poll(repo, api, sender).run("tok") == 0 and sender.sent == [] and repo.done_for == []
    repo, api = Repo([]), Api([1])
    assert poll(repo, api, Sender()).run("tok") == 0 and api.calls == [], "nobody waits: VoiceLink is not asked"


def test_it_asks_at_most_every_fifteen_minutes() -> None:
    clock = [0.0]
    repo, api = Repo([item(A, ["a@example.test"])]), Api([])
    p = poll(repo, api, Sender(), clock)
    p.run("tok")
    clock[0] = EVERY_SECONDS - 1
    p.run("tok")
    assert repo.asked == 1
    clock[0] = EVERY_SECONDS
    p.run("tok")
    assert repo.asked == 2


def test_each_owner_address_and_each_day_is_its_own_message_and_a_broken_item_is_skipped() -> None:
    one = compose(item(A, []), "a@example.test", None, "2026-12-16")
    assert one.idempotency_key != compose(item(A, []), "x@example.test", None, "2026-12-16").idempotency_key != compose(item(A, []), "a@example.test", None, "2026-12-17").idempotency_key
    assert "phone-number" not in one.body, "no link without an https base"
    repo, sender = Repo([{"emails": ["a@example.test"]}, item(B, ["b@example.test"])]), Sender()
    assert poll(repo, Api([1]), sender).run("tok") == 1 and repo.done_for == [B]


def test_it_is_built_only_with_the_switch_and_the_voicelink_login() -> None:
    sender = Sender()
    off = SimpleNamespace(number_renewal=False)
    assert build_stock_poll(off, "http://x", "k", sender) is None  # type: ignore[arg-type]
    no_login = SimpleNamespace(number_renewal=True, voicelink_username=None, voicelink_password=None)
    assert build_stock_poll(no_login, "http://x", "k", sender) is None  # type: ignore[arg-type]
