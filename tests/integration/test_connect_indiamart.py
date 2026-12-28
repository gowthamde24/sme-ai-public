# ruff: noqa: E501, S608
"""IndiaMART end to end, through the real app, the real database and the worker's own puller (28 Dec 2026; part 4 of the connect checks).

With JOBS on and a secret store (WORKSPACE_SECRETS, fake here, Secret Manager in production), and IndiaMART's answers faked (no call leaves the machine):
  * the card connects only with the tick and a key IndiaMART accepts; it stores who, when and lead-tick-indiamart-1; a refused key stores nothing;
  * the worker's pass (INDIAMART_PULL, app/lead_sources/indiamart_pull.py) takes the first window as the last 24 hours and makes the leads once, ask first;
  * the next pass, after 15 minutes, asks from five minutes before the last end: the buyer in the overlap is not a second lead;
  * a key IndiaMART refuses pauses that shop: its card says "needs a new key" (key_expired) and Today has the item; the other shop in the same pass gets its leads;
  * a new key starts the paused shop again.
The database clock is pinned (app.outbox_now) and restored. A key's set_at is written with now() while the pause is written with app.outbox_now(); in production they are the
same clock, so the test stamps each saved key on the pinned clock (stamp_key) to keep their order true. Made-up buyers, +00 numbers."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import operator_sql
import pytest
from conftest import Stack
from connect_support import Shop, another_shop, connect_with_the_tick, plus00, shop_for

from app.config import Settings
from app.connectors.errors import ProviderError
from app.connectors.indiamart import ExternalLead
from app.lead_sources import indiamart
from app.lead_sources.indiamart_pull import build_indiamart_puller
from app.scheduler.session import PrincipalSession

TAG = "indiamart"
GOOD, REFUSED, LATER = "GOOD-indiamart-key-0001", "REFUSED-indiamart-key-0002", "NEW-indiamart-key-00003"
T0 = (datetime.now(UTC) - timedelta(hours=2)).replace(microsecond=0)   # the pinned passes stay before the real clock: a new key's set_at (real now) is later than the pause (pinned)


def pin(at: datetime) -> None:
    operator_sql.sql(f"create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '' as $b$ select timestamptz '{at.isoformat()}' $b$")


def restore_clock() -> None:
    operator_sql.sql("create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '' as $b$ select now() $b$")


@dataclass
class FakeIndiaMart:
    """IndiaMART's answers by key: the leads a GOOD or NEW key sees in a window; a REFUSED key is refused. Records each window asked for."""

    leads: dict[str, list[ExternalLead]] = field(default_factory=dict)
    asked: list[tuple[str, datetime, datetime]] = field(default_factory=list)

    def source_for(self, key: str) -> Any:
        me = self

        class Source:
            def pull(self, start: datetime, end: datetime) -> list[ExternalLead]:
                me.asked.append((key, start, end))
                if key == REFUSED:
                    raise ProviderError("unauthorized")
                return [lead for lead in me.leads.get(key, []) if lead.received_at is None or start <= lead.received_at <= end]

        return Source()


def kept_keys(shop: Shop) -> int:
    """public.workspace_secrets is closed to every client role: read as the operator."""
    return int(operator_sql.sql(f"select count(*) from public.workspace_secrets where tenant_id = '{shop.tenant}' and kind = 'indiamart_key'"))


def stamp_key(shop: Shop, at: datetime) -> None:
    """The key was saved at `at` on the pinned clock (see the module note): as the operator, the table is closed to clients."""
    operator_sql.sql(f"update public.workspace_secrets set set_at = timestamptz '{at.isoformat()}' where tenant_id = '{shop.tenant}' and kind = 'indiamart_key'")


def buyer(query_id: str, name: str, at: datetime) -> ExternalLead:
    return ExternalLead(query_id, "W", name, plus00(), None, "IN", "Need silk sarees for a wedding", at)


@dataclass
class World:
    a: Shop
    b: Shop
    fake: FakeIndiaMart
    puller: Any
    token: str

    def run(self, at: datetime) -> dict[str, int]:
        pin(at)
        return dict(self.puller.run(self.token))


@pytest.fixture(scope="module")
def world(stack: Stack, signup: Any) -> Iterator[World]:
    with shop_for(stack, signup, "imart", workspace_secrets="fake") as a, pytest.MonkeyPatch.context() as mp:
        b = another_shop(a, signup, "imart")
        verdicts = {GOOD: "ok", REFUSED: "ok", LATER: "ok"}   # at connect time IndiaMART accepted all three keys; one is refused later
        mp.setattr(indiamart, "key_status", lambda key: verdicts.get(key, "key_rejected"))
        runtime = a.client.app.state.runtime  # type: ignore[attr-defined]
        fake = FakeIndiaMart()
        settings = Settings(_env_file=None, api_env="development", supabase_url=stack.url, supabase_anon_key=stack.anon_key, indiamart_pull="on")  # type: ignore[call-arg]
        puller = build_indiamart_puller(settings, f"{stack.url}/rest/v1", stack.anon_key, runtime.lead_sources, store=runtime.workspace_secrets.store, source_for=fake.source_for)
        assert puller is not None
        assert a.scheduler is not None
        token = PrincipalSession(f"{stack.url}/auth/v1", stack.anon_key, a.scheduler.email, a.scheduler.password).token()
        try:
            yield World(a, b, fake, puller, token)
        finally:
            restore_clock()


# ---------------------------------------------------------------------------------------------- the card
def test_without_the_tick_or_with_a_refused_key_nothing_is_stored(world: World) -> None:
    a = world.a
    r = a.api("POST", "/lead-sources/cards/indiamart/connect", json={"key": GOOD})
    assert r.status_code == 422 and r.json()["error"]["code"] == "consent_required", r.text
    r = a.api("POST", "/lead-sources/cards/indiamart/connect", json={"key": "UNKNOWN-indiamart-key-9", "consent_confirmed": True})
    assert r.status_code == 422 and r.json()["error"]["code"] == "key_rejected", r.text
    assert not a.rest("lead_sources", {"select": "id", "kind": f"eq.{TAG}"}), "no source was made"
    assert kept_keys(a) == 0, "no key was kept"


@pytest.fixture(scope="module")
def connected(world: World) -> World:
    connect_with_the_tick(world.a, TAG, "lead-tick-indiamart-1", {"key": GOOD, "consent_confirmed": True})   # exactly what the web sends
    connect_with_the_tick(world.b, TAG, "lead-tick-indiamart-1", {"key": REFUSED, "consent_confirmed": True})
    for shop in (world.a, world.b):
        stamp_key(shop, T0 - timedelta(minutes=30))
        operator_sql.open_real_data_gate(shop.tenant)   # the worker pulls only for a workspace whose real-data gate is open
    world.fake.leads[GOOD] = [buyer("IMQ-0001", "Suresh Babu", T0 - timedelta(hours=3)), buyer("IMQ-0002", "Anitha Reddy", T0 - timedelta(minutes=2))]
    return world


def test_the_tick_and_an_accepted_key_connect_it(connected: World) -> None:
    for shop in (connected.a, connected.b):
        assert kept_keys(shop) == 1, "the key is kept (in the secret store; the table holds only its name, never the value)"


# ---------------------------------------------------------------------------------------------- the worker's passes
def test_first_pass_the_last_24_hours_once_and_a_refused_key_beside_it(connected: World) -> None:
    w = connected
    counts = w.run(T0)
    assert counts["businesses"] == 2 and counts["created"] == 2 and counts["expired"] == 1, counts
    (key, start, end) = next(x for x in w.fake.asked if x[0] == GOOD)
    assert end == T0 and start == T0 - timedelta(hours=24), (start, end)
    arrived = w.a.arrivals(TAG)
    assert len(arrived) == 2, arrived
    names = {w.a.contact_of(x["lead_id"])["full_name"] for x in arrived}
    assert names == {"Suresh Babu", "Anitha Reddy"}
    for x in arrived:
        w.a.asks_first(x["lead_id"])   # IndiaMART gives no recorded yes
    # the refused key: paused, and the shop is told on the card and on Today
    assert not w.b.arrivals(TAG)
    card = w.b.card(TAG)
    assert card["problem"] is not None and card["problem"]["code"] == "key_expired", card
    today = w.b.api("GET", "/today")
    assert today.status_code == 200, today.text
    assert any(item["kind"] == "indiamart_key_expired" for item in today.json()["needs_you"]), today.json()["needs_you"]


def test_the_next_pass_overlaps_five_minutes_without_a_second_lead(connected: World) -> None:
    w = connected
    assert w.run(T0 + timedelta(minutes=5))["businesses"] == 0, "not due again within 15 minutes"
    w.fake.leads[GOOD].append(buyer("IMQ-0003", "Kiran Kumar", T0 + timedelta(minutes=10)))
    asked_before = len(w.fake.asked)
    counts = w.run(T0 + timedelta(minutes=16))
    assert counts["businesses"] == 1, ("only the good shop is due; the paused one waits for a new key", counts)
    (key, start, end) = w.fake.asked[asked_before]
    assert key == GOOD and start == T0 - timedelta(minutes=5) and end == T0 + timedelta(minutes=16), (start, end)
    assert counts["created"] == 1 and counts["existing"] >= 1, ("Anitha Reddy is in the overlap again: not a second lead", counts)
    assert len(w.a.arrivals(TAG)) == 3


def test_a_new_key_starts_the_paused_shop_again(connected: World) -> None:
    w = connected
    w.fake.leads[LATER] = [buyer("IMQ-B-0001", "Prasad Rao", T0 + timedelta(minutes=30))]
    connect_with_the_tick(w.b, TAG, "lead-tick-indiamart-1", {"key": LATER, "consent_confirmed": True})
    stamp_key(w.b, T0 + timedelta(minutes=35))   # after the pause (T0)
    assert w.b.card(TAG)["problem"] is None, "a new key clears the card at once"
    counts = w.run(T0 + timedelta(minutes=40))
    assert counts["created"] >= 1, counts
    assert [w.b.contact_of(x["lead_id"])["full_name"] for x in w.b.arrivals(TAG)] == ["Prasad Rao"]
