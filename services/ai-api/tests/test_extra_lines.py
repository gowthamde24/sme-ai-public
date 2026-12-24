"""Extra lines (26 Nov 2026): a workspace's "calls at once" is its own count, enforced by the call gate (inbound hears the line is busy, outbound is refused with a plain reason), the deployment's
cap stays above it; an Owner adds a line from the credits (refused plainly without credits), cancels it for the end of the month; the channel purchase goes through a port with a FAKE provider and the VoiceLink
adapter is a skeleton behind a switch that never buys. Fakes only: no network, no key, nobody is dialled and nothing is bought."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app.extra_lines.channel import ChannelRefused, FakeChannels, VoicelinkChannels
from app.extra_lines.service import ExtraLinesService, LineRoom, LinesBlocked, PoolOrders
from app.telephony import gate
from app.telephony.line_limits import WorkspaceLines
from app.telephony.live import LiveCalls
from app.telephony.plivo_api import FakePlivoApi
from app.telephony.plivo_outbound import OutboundRefused, PlivoOutbound
from app.telephony.voicelink_routes import admit
from tests.fakes import TENANT_A, auth, make_client
from tests.suppression_fakes import CLEAR
from tests.test_ph_inbound import FakeStore
from tests.test_pl_inbound import BASE, OWNER
from tests.test_pl_outbound import INDIA_10AM, FakeRepo

URL = f"/v1/tenants/{TENANT_A.id}/extra-lines"
LINES_URL = f"/v1/tenants/{TENANT_A.id}/phone-lines"
TENANT = TENANT_A.id
LINE = "+918065590140"
CALLER = "+919000000998"
NOW = datetime.now(UTC)
KEY = "press-0001-abcdef"


# ---------------------------------------------------------------------------------------------------------------------------------- the gate
def settings(max_concurrent: int = 8) -> gate.Settings:
    return gate.Settings(mode="live", live_confirmed=True, sandbox_numbers=frozenset(), max_concurrent=max_concurrent, outbound=True)


def inbound_facts(**kw: Any) -> gate.InboundFacts:
    return gate.InboundFacts(to_number=LINE, now=NOW, line_known=True, inbound_on=True, from_number=CALLER, **kw)


def test_an_inbound_call_beyond_the_workspaces_lines_hears_busy_and_below_it_is_answered() -> None:
    assert isinstance(gate.check_inbound(settings(), inbound_facts(workspace_lines=2, active_calls_workspace=1)), gate.InboundDecision)
    full = gate.check_inbound(settings(), inbound_facts(workspace_lines=2, active_calls_workspace=2))
    assert isinstance(full, gate.Refused) and full.reason == "too_many_calls"


def test_the_deployments_cap_stays_above_every_workspaces_lines() -> None:
    over = gate.check_inbound(settings(max_concurrent=3), inbound_facts(workspace_lines=20, active_calls_workspace=1, active_calls_total=3))
    assert isinstance(over, gate.Refused) and over.reason == "too_many_calls", "20 lines in this workspace do not lift the deployment's safety cap"


def test_a_workspace_without_a_count_is_limited_by_the_deployment_alone() -> None:
    assert isinstance(gate.check_inbound(settings(), inbound_facts(workspace_lines=None, active_calls_workspace=99)), gate.InboundDecision)


def test_the_gate_of_an_outbound_call_counts_the_workspaces_lines_too() -> None:
    placer, repo, _ = outbound(lines=2, active=2)
    with pytest.raises(OutboundRefused) as full:
        placer.place("tok", TENANT, OWNER, approval_kind="owner_test", business="Padma Silks")
    assert full.value.reason == "too_many_calls"
    assert [r["refuse_reason"] for r in repo.rows.values()] == ["too_many_calls"], "the refusal is kept on a call row with its closed word"


def outbound(*, lines: int | None, active: int, total_calls: int = 0, rpc_down: bool = False) -> tuple[PlivoOutbound, FakeRepo, FakePlivoApi]:
    repo, api = FakeRepo(), FakePlivoApi()
    gs = gate.Settings(mode="sandbox", sandbox_numbers=frozenset({OWNER}), max_concurrent=8, outbound=True)
    limits = None
    if lines is not None:
        rpc = SimpleNamespace(call=lambda token, fn, args: (_ for _ in ()).throw(RuntimeError("down")) if rpc_down else lines)
        limits = WorkspaceLines(rpc, lambda: "system")
    placer = PlivoOutbound(api=api, repo=repo, gate_settings=gs, public_base=BASE, active_calls=lambda: total_calls, clock=lambda: INDIA_10AM, do_not_contact=CLEAR, lines=limits, active_for_tenant=(lambda t: active) if limits else None)
    return placer, repo, api


def test_an_outbound_call_is_placed_while_the_workspace_has_a_free_line() -> None:
    placer, repo, api = outbound(lines=3, active=2)
    placed = placer.place("tok", TENANT, OWNER, approval_kind="owner_test", business="Padma Silks")
    assert repo.rows[placed.call_id]["state"] == "ringing" and len(api.placed) == 1


def test_a_lookup_of_the_lines_that_fails_never_refuses_a_call() -> None:
    placer, repo, api = outbound(lines=3, active=99, rpc_down=True)
    placer.place("tok", TENANT, OWNER, approval_kind="owner_test", business="Padma Silks")
    assert len(api.placed) == 1, "an unreadable count falls back to the deployment's own cap"


# ---------------------------------------------------------------------------------------------------------------------------------- the VoiceLink inbound admission
def admit_with(lines: int | None, active_here: int, total: int = 0, max_concurrent: int = 8) -> Any:
    line = {"tenant_id": str(TENANT), "inbound_on": True, "provider": "voicelink", "kyc_blocked": False}
    if lines is not None:
        line["lines"] = lines
    start = SimpleNamespace(from_number=CALLER, to_number=LINE)
    live = LiveCalls()
    for _ in range(active_here):
        live.add(TENANT, uuid.uuid4(), SimpleNamespace())  # type: ignore[arg-type]
    return asyncio.run(admit(start, settings(max_concurrent), find_line=FakeStore(line=line).line_find, active_calls=total, now=NOW, tenant_active=live.count_for_tenant))


def test_the_voicelink_admission_reads_the_workspaces_lines_from_the_line_row() -> None:
    assert admit_with(lines=2, active_here=1).tenant_id == TENANT
    refused = admit_with(lines=2, active_here=2)
    assert isinstance(refused, gate.Refused) and refused.reason == "too_many_calls"
    assert admit_with(lines=None, active_here=5).tenant_id == TENANT, "the old behaviour when no count is given"
    other = admit_with(lines=3, active_here=3)
    assert isinstance(other, gate.Refused)


# ---------------------------------------------------------------------------------------------------------------------------------- the counters
def test_live_calls_count_per_workspace_from_this_process_and_from_the_database() -> None:
    live = LiveCalls()
    other = uuid.uuid4()
    live.add(TENANT, uuid.uuid4(), SimpleNamespace())  # type: ignore[arg-type]
    live.add(other, uuid.uuid4(), SimpleNamespace())  # type: ignore[arg-type]
    assert live.count_for_tenant(TENANT) == 1 and live.count_for_tenant(other) == 1
    live.tenant_live, live.tenant_at = {str(TENANT): 3}, 1.0e12   # a far-future monotonic stamp stands for "just refreshed"
    assert live.count_for_tenant(TENANT) == 3, "a call on another instance is counted from the database"
    live.tenant_at = 0.0
    assert live.count_for_tenant(TENANT) == 1, "a stale database count is ignored"


def test_the_lines_are_remembered_for_a_few_seconds_and_forgotten_when_one_is_bought() -> None:
    asked: list[str] = []
    clock = [0.0]

    def call(token: str, fn: str, args: dict[str, Any]) -> int:
        asked.append(fn)
        return 4

    limits = WorkspaceLines(SimpleNamespace(call=call), lambda: "system", clock=lambda: clock[0])
    assert limits.total(TENANT) == 4 and limits.total(TENANT) == 4 and asked == ["phone_workspace_lines"]
    clock[0] = 20.0
    assert limits.total(TENANT) == 4 and len(asked) == 2
    limits.forget(TENANT)
    limits.total(TENANT)
    assert len(asked) == 3


# ---------------------------------------------------------------------------------------------------------------------------------- the service and the routes
class Repo:
    """The database's rules in miniature: charge, record, refund, cancel."""

    def __init__(self, *, balance: int = 50000, enabled: bool = True, numbers: int = 1, cap: int = 20) -> None:
        self.balance, self.enabled, self.numbers, self.cap = balance, enabled, numbers, cap
        self.rows: dict[uuid.UUID, dict[str, Any]] = {}
        self.keys: dict[str, uuid.UUID] = {}
        self.price = 19900   # Rs 199 a month (owner, 23 Dec 2026)
        self.renew_answer: dict[str, Any] = {"renewed": 0, "grace": 0, "paused": 0, "ended": 0}
        self.renew_fails = False
        self.sold_max: int | None = None   # migration 998811: None = no server account said it yet
        self.sold_elsewhere = 0            # the extra lines of the other shops
        self.open_alerts: set[str] = set()
        self.room_fails = False
        self.orders: dict[str, Any] = {"orders_today": 0, "channels_month": 0}

    def room(self, token: str, room: LineRoom, refused: bool = False) -> dict[str, Any]:
        if self.room_fails:
            raise RuntimeError("database down")
        self.sold_max = room.most
        sold = self.sold_elsewhere + len([r for r in self.rows.values() if r["status"] != "ended"])
        word = "full" if refused else "near" if sold >= room.warn_at else None
        told = word is not None and word not in self.open_alerts
        if word is not None:
            self.open_alerts.add(word)
        return {"sold": sold, "max": room.most, "told": told, **self.orders}

    def _json(self, r: dict[str, Any], replayed: bool = False) -> dict[str, Any]:
        return {**r, "working": r["status"] in ("active", "grace") and r["channel_state"] == "bought", "replayed": replayed}

    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        live = [r for r in self.rows.values() if r["status"] != "ended"]
        working = [r for r in live if r["channel_state"] == "bought"]
        return {"enabled": self.enabled, "price_paise": self.price, "cap": self.cap, "numbers": self.numbers, "included": 2 * self.numbers, "total": 2 * self.numbers + len(working),
                "can_add": self.enabled and self.numbers > 0 and 2 * self.numbers + len(live) < self.cap, "extra": [self._json(r) for r in live]}

    def buy(self, token: str, tenant_id: uuid.UUID, key: str) -> dict[str, Any]:
        if key in self.keys:
            return self._json(self.rows[self.keys[key]], True)
        if not self.enabled:
            raise LinesBlocked("paused")
        if self.numbers == 0:
            raise LinesBlocked("no_number")
        if 2 * self.numbers + len([r for r in self.rows.values() if r["status"] != "ended"]) + 1 > self.cap:
            raise LinesBlocked("at_limit")
        if self.sold_max is not None and self.sold_elsewhere + len([r for r in self.rows.values() if r["status"] != "ended"]) + 1 > self.sold_max:
            raise LinesBlocked("server_full")
        if self.balance < self.price:
            raise LinesBlocked("not_enough_credits")
        self.balance -= self.price
        row = {"id": str(uuid.uuid4()), "status": "active", "price_paise": self.price, "paid_until": "2026-12-26T00:00:00Z", "cancel_at_period_end": False, "grace_until": None, "channel_state": "checking"}
        self.rows[uuid.UUID(str(row["id"]))] = row
        self.keys[key] = uuid.UUID(str(row["id"]))
        return self._json(row)

    def by_key(self, token: str, tenant_id: uuid.UUID, key: str) -> dict[str, Any] | None:
        return self._json(self.rows[self.keys[key]], True) if key in self.keys else None

    def confirm(self, line_id: uuid.UUID) -> None:
        """What the worker's read does in the database: VoiceLink shows the channel, the line works."""
        self.rows[line_id]["channel_state"] = "bought"

    def cancel(self, token: str, tenant_id: uuid.UUID, line_id: uuid.UUID, cancel: bool) -> dict[str, Any]:
        if line_id not in self.rows or self.rows[line_id]["status"] == "ended":
            raise LinesBlocked("not_found")
        row = self.rows[line_id]
        if cancel and row["channel_state"] == "checking":   # not set up yet: it ends now and the money goes back
            row.update(status="ended", channel_state="failed", cancel_at_period_end=True)
            self.balance += row["price_paise"]
            return self._json(row)
        row["cancel_at_period_end"] = cancel
        return self._json(row)

    def renew(self, token: str, limit: int) -> dict[str, Any]:
        if self.renew_fails:
            raise RuntimeError("database down")
        return self.renew_answer


def world(repo: Repo | None = None, channels: FakeChannels | None = None, forgotten: list[uuid.UUID] | None = None, alerts: list[str] | None = None, production: bool = False) -> tuple[Any, Repo, FakeChannels, ExtraLinesService]:
    repo, channels = repo or Repo(), channels or FakeChannels()
    service = ExtraLinesService(repo, channels, alert=(alerts.append if alerts is not None else None), forget=(forgotten.append if forgotten is not None else None), is_production=production)
    client, _ = make_client(extra_lines=service)
    return client, repo, channels, service


def test_the_overview_gives_the_price_in_rupees_the_limit_and_the_lines() -> None:
    client, *_ = world()
    r = client.get(URL, headers=auth("a_owner"))
    assert r.status_code == 200 and r.json() == {"enabled": True, "price_rupees": 199, "cap": 20, "numbers": 1, "included": 2, "total": 2, "can_add": True, "last_not_added": False, "extra": []}
    assert r.headers["cache-control"] == "no-store"
    assert client.get(URL, headers=auth("a_admin")).status_code == 200
    for user in ("a_sales", "a_viewer"):
        assert client.get(URL, headers=auth(user)).status_code == 403


def test_the_routes_answer_404_when_the_switch_is_off() -> None:
    client, _ = make_client()
    assert client.get(URL, headers=auth("a_owner")).status_code == 404
    assert client.post(URL, json={"key": KEY}, headers=auth("a_owner")).status_code == 404


def test_an_owner_adds_a_line_it_is_checked_paid_and_works_once_voicelink_shows_it() -> None:
    forgotten: list[uuid.UUID] = []
    client, repo, channels, _ = world(forgotten=forgotten)
    r = client.post(URL, json={"key": KEY}, headers=auth("a_owner"))
    assert r.status_code == 201 and r.json()["working"] is False and r.json()["status"] == "active", "being added: not working yet"
    assert repo.balance == 50000 - 19900, "Rs 199 left the credits"
    assert channels.checked == [TENANT], "the shop's client was checked before the charge"
    assert forgotten == [TENANT], "the call gate asks again for this workspace's lines"
    assert client.get(URL, headers=auth("a_owner")).json()["total"] == 2, "not counted until VoiceLink shows it"
    repo.confirm(uuid.UUID(r.json()["id"]))
    assert client.get(URL, headers=auth("a_owner")).json()["total"] == 3


def test_the_same_press_twice_is_one_line_and_one_charge() -> None:
    client, repo, channels, _ = world()
    a = client.post(URL, json={"key": KEY}, headers=auth("a_owner")).json()
    b = client.post(URL, json={"key": KEY}, headers=auth("a_owner")).json()
    assert a["id"] == b["id"] and repo.balance == 50000 - 19900 and len(repo.rows) == 1


def test_only_the_owner_adds_or_cancels() -> None:
    client, repo, _, _ = world()
    for user in ("a_admin", "a_sales", "a_viewer"):
        assert client.post(URL, json={"key": KEY}, headers=auth(user)).status_code == 403
    assert repo.balance == 50000 and repo.rows == {}


def test_without_enough_credits_it_is_refused_in_plain_words_and_nothing_is_taken_or_bought() -> None:
    client, repo, channels, _ = world(Repo(balance=100))
    r = client.post(URL, json={"key": KEY}, headers=auth("a_owner"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "lines_unavailable" and r.json()["error"]["reason"] == "not_enough_credits"
    assert "Add credits" in r.json()["error"]["message"] and "Rs" not in r.json()["error"]["message"]
    assert repo.balance == 100 and repo.rows == {}


@pytest.mark.parametrize(("repo", "reason"), [(Repo(enabled=False), "paused"), (Repo(numbers=0), "no_number"), (Repo(cap=2), "at_limit")])
def test_every_other_refusal_is_a_closed_word_with_a_sentence(repo: Repo, reason: str) -> None:
    client, *_ = world(repo)
    r = client.post(URL, json={"key": KEY}, headers=auth("a_owner"))
    assert r.status_code == 409 and r.json()["error"]["reason"] == reason and r.json()["error"]["message"]


@pytest.mark.parametrize(("code", "word", "status"), [("SM954", "paused", 409), ("SM955", "at_limit", 409), ("SM956", "no_number", 409), ("SM957", "not_enough_credits", 409), ("SM958", "not_found", 404), ("SM959", "server_full", 409)])
def test_a_refusal_of_the_real_database_client_keeps_its_word(code: str, word: str, status: int) -> None:
    """Through the real client, not the fake repository: the SQL code must never be the reason (found by the integration run of 24 Dec 2026)."""
    import httpx

    from app.extra_lines.routes import WORDS, _blocked
    from app.extra_lines.service import PostgrestLinesRepository

    http = httpx.Client(base_url="https://db.test", transport=httpx.MockTransport(lambda r: httpx.Response(400, json={"code": code, "message": "x"})))
    with pytest.raises(LinesBlocked) as refused:
        PostgrestLinesRepository("https://db.test", "anon", client=http).buy("tok", TENANT, KEY)
    answer = _blocked(refused.value)
    assert refused.value.reason == word and answer.status_code == status and answer.message == WORDS[word]


@pytest.mark.parametrize(("why", "word"), [("no_free_channel", "lines_later"), ("vendor_unavailable", "unavailable"), ("wallet_low", "unavailable"), ("held", "unavailable")])
def test_an_empty_pool_has_its_own_words_and_nothing_is_charged(why: str, word: str) -> None:
    class Refusing(FakeChannels):
        def precheck(self, **kw: Any) -> None:
            raise ChannelRefused(why)

    client, repo, *_ = world(channels=Refusing())
    r = client.post(URL, json={"key": KEY}, headers=auth("a_owner"))
    assert r.status_code == 409 and r.json()["error"]["reason"] == word and repo.balance == 50000 and not repo.rows
    assert ("getting more lines ready" in r.json()["error"]["message"]) == (word == "lines_later") and "minutes" not in r.json()["error"]["message"]


@pytest.mark.parametrize(("said", "limits", "word"), [
    ({"orders_today": 0, "channels_month": 1}, PoolOrders(1, 3), "lines_coming"),
    ({"orders_today": 1, "channels_month": 2}, PoolOrders(1, 3), "lines_later"),   # today's order is made
    ({"orders_today": 0, "channels_month": 3}, PoolOrders(1, 3), "lines_later"),   # the month's channels are bought
    ({"orders_today": 0, "channels_month": 0}, None, "lines_later"),               # the pool is not filled by itself (or the API doesn't know)
    ({}, PoolOrders(1, 3), "lines_later"),                                         # an older database gives no counts
    (None, PoolOrders(1, 3), "lines_later"),                                       # the database can't be asked
])
def test_15_minutes_is_said_only_while_an_order_is_still_possible(said: dict[str, Any] | None, limits: PoolOrders | None, word: str) -> None:
    repo = Repo()
    repo.orders, repo.room_fails = said or {}, said is None
    client, _ = make_client(extra_lines=ExtraLinesService(repo, FakeChannels(refuse="no_free_channel"), room=LineRoom(7, 4), orders=limits))
    r = client.post(URL, json={"key": KEY}, headers=auth("a_owner"))
    message = r.json()["error"]["message"]
    assert r.status_code == 409 and r.json()["error"]["reason"] == word and repo.balance == 50000 and not repo.rows
    assert message == ("We're getting more lines ready. Please try again in about 15 minutes. You were not charged." if word == "lines_coming"
                       else "We're getting more lines ready. Please try again later. You were not charged.")


def test_the_pools_limits_come_from_the_workers_settings() -> None:
    from app.config import Settings
    from app.extra_lines.wiring import pool_orders

    on: dict[str, Any] = {"voicelink_channel_supply": True, "voicelink_channel_buy": True}
    assert pool_orders(Settings()) == PoolOrders(0, 0) and pool_orders(Settings(**on)) == PoolOrders(1, 3)
    for off in ({"voicelink_channel_supply": False}, {"voicelink_channel_buy": False}, {"voicelink_channel_min_free": 0}):
        assert pool_orders(Settings(**{**on, **off})) == PoolOrders(0, 0), off


def test_the_overview_says_when_the_newest_purchase_was_refunded() -> None:
    client, repo, *_ = world()
    was = repo.get
    repo.get = lambda token, tenant_id: {**was(token, tenant_id), "last_not_added": True}  # type: ignore[method-assign]
    assert client.get(URL, headers=auth("a_owner")).json()["last_not_added"] is True


def roomy(repo: Repo, most: int, warn_at: int = 4) -> tuple[Any, list[tuple[str, str]]]:
    mails: list[tuple[str, str]] = []
    client, _ = make_client(extra_lines=ExtraLinesService(repo, FakeChannels(), room=LineRoom(most, warn_at), mail=lambda s, d: mails.append((s, d))))
    return client, mails


def test_no_line_is_sold_beyond_what_the_server_carries_and_nothing_is_charged() -> None:
    repo = Repo()
    repo.sold_elsewhere = 6
    client, mails = roomy(repo, most=7)
    assert client.post(URL, json={"key": KEY}, headers=auth("a_owner")).status_code == 201, "the last place"
    paid = repo.balance
    for n in (2, 3):
        r = client.post(URL, json={"key": f"press-000{n}-abcdef"}, headers=auth("a_owner"))
        assert r.status_code == 409 and r.json()["error"]["message"] == "We can't add a line right now. Write to us and we'll make room for you."
        assert r.json()["error"]["reason"] == "server_full"
    assert repo.balance == paid and len(repo.rows) == 1
    assert [s for s, _ in mails] == ["6 extra lines are sold", "An extra line could not be sold: no room"], "each told once"
    assert all("Padma" not in s + d and "+91" not in s + d and str(TENANT) not in s + d for s, d in mails)


def test_the_team_is_told_when_the_fourth_extra_line_is_sold() -> None:
    repo = Repo()
    client, mails = roomy(repo, most=7)
    repo.balance = 1_000_000
    for n in range(1, 6):
        assert client.post(URL, json={"key": f"press-000{n}-abcdef"}, headers=auth("a_owner")).status_code == 201
        assert len(mails) == (0 if n < 4 else 1), n
    assert mails[0][0] == "4 extra lines are sold" and "the most is 7" in mails[0][1]


def test_when_the_room_cannot_be_written_nothing_is_charged() -> None:
    repo = Repo()
    repo.room_fails = True
    client, mails = roomy(repo, most=7)
    r = client.post(URL, json={"key": KEY}, headers=auth("a_owner"))
    assert r.status_code == 409 and r.json()["error"]["reason"] == "unavailable" and repo.balance == 50000 and mails == []


def test_a_message_that_fails_never_spoils_a_purchase() -> None:
    def broken(subject: str, detail: str) -> None:
        raise RuntimeError("mail down")

    repo = Repo()
    repo.sold_elsewhere = 1   # told already before the purchase
    client, _ = make_client(extra_lines=ExtraLinesService(repo, FakeChannels(), room=LineRoom(7, 1), mail=broken))
    assert client.post(URL, json={"key": KEY}, headers=auth("a_owner")).status_code == 201


def test_the_room_is_the_servers_limit_minus_the_reserve() -> None:
    from app.config import Settings
    from app.extra_lines.wiring import build_extra_lines, line_room

    assert line_room(Settings(telephony_max_concurrent=10)) == LineRoom(most=7, warn_at=4)
    assert line_room(Settings()) == LineRoom(most=0, warn_at=4), "today's limit of 2 leaves no room at all"
    assert line_room(Settings(telephony_max_concurrent=10, extra_lines_reserve=5, extra_lines_warn_at=2)) == LineRoom(most=5, warn_at=2)
    told: list[tuple[str, str]] = []
    phone = SimpleNamespace(store=None, capacity=SimpleNamespace(notice=lambda s, d: told.append((s, d))))
    service = build_extra_lines(Settings(extra_lines=True, telephony_max_concurrent=10), "http://rest", "anon", phone=phone)
    assert service is not None and service._room == LineRoom(7, 4) and service._mail is phone.capacity.notice


def test_a_purchase_that_is_not_possible_charges_nothing_and_tells_nobody() -> None:
    alerts: list[str] = []
    client, repo, _, _ = world(channels=FakeChannels(refuse="wallet_low"), alerts=alerts)
    r = client.post(URL, json={"key": KEY}, headers=auth("a_owner"))
    assert r.status_code == 409 and r.json()["error"]["reason"] == "unavailable" and r.json()["error"]["message"] == "Not possible right now. You were not charged. Please try again later."
    assert repo.balance == 50000 and repo.rows == {}, "checked before the charge: nothing taken, no line"
    assert alerts == [], "an ordinary refusal sends no team message"


def test_a_repeated_press_after_a_lost_answer_never_charges_twice() -> None:
    channels = FakeChannels()
    client, repo, _, _ = world(channels=channels)
    first = client.post(URL, json={"key": KEY}, headers=auth("a_owner")).json()
    channels.refuse = "no_free_channel"   # the pool is empty now (our own line took the last channel)
    again = client.post(URL, json={"key": KEY}, headers=auth("a_owner"))
    assert again.status_code == 201 and again.json()["id"] == first["id"], "the same press gets its line, not a refusal"
    assert repo.balance == 50000 - 19900 and channels.checked == [TENANT], "checked and charged once"


def test_a_repeated_press_whose_line_failed_is_never_shown_as_a_success() -> None:
    client, repo, _, _ = world()
    first = client.post(URL, json={"key": KEY}, headers=auth("a_owner")).json()
    repo.rows[uuid.UUID(first["id"])].update(channel_state="failed", status="ended")   # refunded after 15 minutes
    again = client.post(URL, json={"key": KEY}, headers=auth("a_owner"))
    assert again.status_code == 409 and again.json()["error"]["reason"] == "not_added", "its own word: the screen drops the key only on this one"


def test_with_the_switch_off_the_worker_still_refunds_lines_left_being_added() -> None:
    from app.extra_lines.wiring import build_extra_lines_pass

    run = build_extra_lines_pass(SimpleNamespace(**{**VL_BASE, "admin_environment": "production", "is_development": False, "extra_lines": False, "voicelink_channel_buy": False}), "https://db.test/rest/v1", "anon")  # type: ignore[arg-type]
    assert run is not None, "EXTRA_LINES off: the pass only refunds (it never writes to VoiceLink)"


def test_without_a_server_identity_nothing_is_charged() -> None:
    class NoServer(Repo):
        def can_report(self) -> bool:
            return False

    client, repo, _, _ = world(NoServer())
    assert client.post(URL, json={"key": KEY}, headers=auth("a_owner")).status_code == 409 and repo.rows == {}


def test_in_production_with_the_fake_provider_the_team_is_told_to_buy_the_channel_by_hand() -> None:
    alerts: list[str] = []
    client, *_ = world(alerts=alerts, production=True)
    assert client.post(URL, json={"key": KEY}, headers=auth("a_owner")).status_code == 201
    assert len(alerts) == 1 and "by hand" in alerts[0]


def test_cancel_works_to_the_end_of_the_month_and_keep_takes_it_back() -> None:
    client, repo, _, _ = world()
    line = client.post(URL, json={"key": KEY}, headers=auth("a_owner")).json()
    repo.confirm(uuid.UUID(line["id"]))
    gone = client.post(f"{URL}/{line['id']}/cancel", headers=auth("a_owner"))
    assert gone.status_code == 200 and gone.json()["cancel_at_period_end"] is True and gone.json()["working"] is True
    assert client.get(URL, headers=auth("a_owner")).json()["total"] == 3, "it still works until the month ends"
    assert client.post(f"{URL}/{line['id']}/keep", headers=auth("a_owner")).json()["cancel_at_period_end"] is False
    assert client.post(f"{URL}/{uuid.uuid4()}/cancel", headers=auth("a_owner")).status_code == 404
    assert client.post(f"{URL}/{line['id']}/cancel", headers=auth("a_admin")).status_code == 403


def test_the_lines_card_shows_this_workspaces_lines_and_its_own_calls() -> None:
    live = LiveCalls()
    live.add(TENANT, uuid.uuid4(), SimpleNamespace())  # type: ignore[arg-type]
    live.add(uuid.uuid4(), uuid.uuid4(), SimpleNamespace())  # type: ignore[arg-type]   # another workspace's call is not shown here
    service = ExtraLinesService(Repo(), FakeChannels())
    client, _ = make_client(extra_lines=service, live_calls=live, phone_inbound=SimpleNamespace(gate_settings=SimpleNamespace(max_concurrent=8)))
    r = client.get(LINES_URL, headers=auth("a_owner"))
    assert r.json() == {"total": 2, "in_use": 1, "lines": [{"n": 1, "state": "on_call"}, {"n": 2, "state": "open"}]}, "the workspace's own two lines, not the deployment's eight"


def test_with_the_switch_off_the_card_is_the_deployments_count_as_before() -> None:
    client, _ = make_client(live_calls=LiveCalls(), phone_inbound=SimpleNamespace(gate_settings=SimpleNamespace(max_concurrent=3)))
    assert client.get(LINES_URL, headers=auth("a_owner")).json()["total"] == 3


# ---------------------------------------------------------------------------------------------------------------------------------- the worker's pass
def test_a_cancel_while_being_added_ends_it_and_gives_the_money_back() -> None:
    client, repo, _, _ = world()
    line = client.post(URL, json={"key": KEY}, headers=auth("a_owner")).json()
    gone = client.post(f"{URL}/{line['id']}/cancel", headers=auth("a_owner"))
    assert gone.status_code == 200 and gone.json()["status"] == "ended" and repo.balance == 50000


def test_the_pass_renews_the_money_then_runs_the_one_writer_and_the_daily_check() -> None:
    repo = Repo()
    repo.renew_answer = {"renewed": 1, "grace": 0, "paused": 0, "ended": 1}
    _, _, channels, service = world(repo)
    assert service.renew("system") == 2 and channels.runs == 1
    repo.renew_fails = True
    assert service.renew("system") == 0 and channels.runs == 2, "a failed renewal never stops the channels"


# ---------------------------------------------------------------------------------------------------------------------------------- the VoiceLink adapter's first checks, the wiring
class Store:
    def __init__(self, state: dict[str, Any]) -> None:
        self.state = state

    def channel_target(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self.state

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        raise AssertionError(f"the check before a charge must not call {name}")


class Untouchable:
    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        raise AssertionError(f"the channel adapter must not call {name}")


@pytest.mark.parametrize(("enabled", "state", "reason"), [(False, {"client_id": 7}, "switch_off"), (True, {"client_id": None}, "no_account"), (True, {"client_id": 7, "hold": "hand_change"}, "held")])
def test_the_check_before_a_charge_refuses_without_asking_voicelink(enabled: bool, state: dict[str, Any], reason: str) -> None:
    """The rest (the client's numbers, the free pool, the one-writer pass) is proven in test_extra_channel_voicelink.py against a fake VoiceLink."""
    with pytest.raises(ChannelRefused) as refused:
        VoicelinkChannels(Untouchable(), Store(state), enabled=enabled).precheck(tenant_id=TENANT, token="t")  # type: ignore[arg-type]
    assert refused.value.reason == reason


VL_BASE = dict(voicelink_username=None, voicelink_password=None, picker_wallet_floor_inr=1000, voicelink_api_base="https://example.test/api/v1")


def test_the_wiring_refuses_to_start_rather_than_fake_a_channel() -> None:
    from pydantic import SecretStr

    from app.extra_lines.wiring import ChannelSetupError, build_extra_lines, build_extra_lines_pass

    def s(**kw: Any) -> Any:
        return SimpleNamespace(**{**VL_BASE, "admin_environment": "staging", "is_development": True, "extra_lines": True, "voicelink_channel_buy": False, "voicelink_channel_supply": False, "telephony_max_concurrent": 2, "extra_lines_reserve": 3, "extra_lines_warn_at": 4, **kw})

    assert build_extra_lines(s(extra_lines=False), "https://db.test/rest/v1", "anon") is None
    staging = build_extra_lines(s(), "https://db.test/rest/v1", "anon")
    assert staging is not None and isinstance(staging._channels, FakeChannels), "the fake provider only outside production"
    with pytest.raises(ChannelSetupError):
        build_extra_lines(s(voicelink_channel_buy=True), "https://db.test/rest/v1", "anon")   # the switch without a login: never a silent fake
    prod = {"admin_environment": "production", "is_development": False}
    with pytest.raises(ChannelSetupError):
        build_extra_lines(s(**prod), "https://db.test/rest/v1", "anon")
    with pytest.raises(ChannelSetupError):
        build_extra_lines_pass(s(**prod, voicelink_channel_buy=True), "https://db.test/rest/v1", "anon")   # the production worker refuses to start too
    real = build_extra_lines_pass(s(**prod, voicelink_channel_buy=True, voicelink_username=SecretStr("u"), voicelink_password=SecretStr("p")), "https://db.test/rest/v1", "anon")
    assert real is not None
    worker = build_extra_lines(s(**prod, voicelink_channel_buy=True, voicelink_username=SecretStr("u"), voicelink_password=SecretStr("p")), "https://db.test/rest/v1", "anon", from_request=False)
    assert worker is not None and isinstance(worker._channels, VoicelinkChannels) and worker._repo.can_report(), "the worker's own token reports and locks"  # type: ignore[attr-defined]


def test_a_line_that_could_not_be_renewed_is_a_needs_you_item_with_one_plain_sentence() -> None:
    from app.today.service import needs_item

    item = needs_item({"kind": "line_renewal", "id": str(uuid.uuid4()), "customer": "Balance", "city": None, "agent": "followup_desk", "ref": "lines", "amount_paise": None, "at": NOW.isoformat(),
                       "target": {"type": "billing", "id": str(TENANT)}})
    assert item.kind == "line_renewal" and item.target.type == "billing"
    assert "not enough credits" in item.summary and "Add credits" in item.summary
