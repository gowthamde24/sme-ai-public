"""Call back people who hung up (25 Dec 2026, HUNG_UP_CALL_BACK; docs/contracts/caller-number.md): a caller nobody helped is one entry for a PERSON to call back; off, nothing is kept, exactly as before. Nothing dials.
The database side is pgTAP 488."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from typing import Any

import pytest

from app.config import Settings
from app.telephony.call_back_number import NumberKeeper, not_helped, was_helped
from app.today.models import NeedsYouItem
from app.today.service import _summary
from tests.test_call_back_number import NUMBER, NumberStore, inbound_plan
from tests.test_dv_browser_voice import arun
from tests.test_ph_call import CALL, TENANT, Call, parts_for

KEYS: dict[str, Any] = {"version": 2, "phone": "ab" * 32}
OLDER = {"phone": ["cd" * 32]}


class Store(NumberStore):
    def __init__(self, fails: bool = False) -> None:
        super().__init__(fails)
        self.hung: list[tuple[uuid.UUID, str, Any, Any, str]] = []
        self.closed: list[str] = []

    def keep_hung_up(self, tenant_id: uuid.UUID, call_id: uuid.UUID, phone: str, keys: dict[str, Any], also: dict[str, Any], why: str, seconds: int) -> bool:
        if self.fails:
            raise RuntimeError(f"database down for {phone}")
        self.hung.append((call_id, phone, keys, also, why))
        return True

    def close_hung_up(self, tenant_id: uuid.UUID, phone: str) -> None:
        self.closed.append(phone)


def keeper(store: Store, number: str | None = NUMBER, *, on: bool = True, keys: Any = (KEYS, OLDER)) -> NumberKeeper:
    return NumberKeeper(store, TENANT, number, hung_up_keys=(lambda n: keys) if on else None)


ASKED = {"who": "caller", "text": "what time do you open?"}
HELLO = {"who": "assistant", "text": "Hello, Sri Textiles."}
SAID = {"who": "assistant", "text": "We open at nine."}


@pytest.mark.parametrize("why,transcript,seconds,out", [
    ("caller_hung_up", [HELLO], 4.0, "hung_up"),
    ("caller_hung_up", [HELLO, ASKED, SAID], 9.9, "hung_up"),
    ("caller_hung_up", [HELLO], 40.0, "hung_up"),            # nobody spoke
    ("caller_hung_up", [HELLO, ASKED], 25.0, "hung_up"),     # waited for an answer that did not come
    ("caller_hung_up", [HELLO, ASKED, {"who": "assistant", "text": "  "}], 25.0, "hung_up"),
    ("caller_hung_up", [HELLO, ASKED, SAID], 25.0, None),    # helped, then hung up: an ordinary call
    ("goodbye", [HELLO, ASKED, SAID], 8.0, None),
    ("silence", [HELLO], 20.0, None),                        # we ended it: a pocket call is not a hang-up
    ("error", [HELLO], 2.0, "not_through"),
    ("error", [HELLO, ASKED, SAID], 30.0, None),
    (None, [], 1.0, None),
])
def test_which_calls_left_the_caller_without_help(why: str | None, transcript: list[dict[str, Any]], seconds: float, out: str | None) -> None:
    assert not_helped(why, transcript, seconds) == out


def test_a_person_who_took_the_call_over_counts_as_help() -> None:
    assert was_helped([HELLO, ASKED, {"who": "person", "text": "I am the owner."}]) and not was_helped([HELLO, SAID])


async def _hang_up_early(store: Store, on: bool, number: str | None = NUMBER) -> None:
    call = await Call(parts_for("hmm"), inbound_plan(number), number_keeper=keeper(store, number, on=on)).start()
    await call.after_opening()
    await call.sim.hang_up()
    await call.result()


@arun
async def test_a_caller_who_hangs_up_at_once_is_kept_for_a_person_to_call_back() -> None:
    store = Store()
    await _hang_up_early(store, True)
    assert [(n, k, a, w) for _, n, k, a, w in store.hung] == [(NUMBER, KEYS, OLDER, "hung_up")] and store.kept == [] and store.closed == []


@arun
async def test_with_the_switch_off_nothing_at_all_is_written() -> None:
    store = Store()
    await _hang_up_early(store, False)
    assert store.hung == [] and store.kept == [] and store.closed == [] and store.cleared == []


@arun
async def test_a_hidden_number_is_never_kept() -> None:
    store = Store()
    await _hang_up_early(store, True, None)
    assert store.hung == [] and store.closed == []


@arun
async def test_a_caller_with_a_to_do_of_their_own_is_kept_as_before_and_closes_the_older_entry() -> None:
    store = Store()
    call = await Call(parts_for("hmm"), inbound_plan(), number_keeper=keeper(store)).start()
    await call.after_opening()
    await call.sim.press("1")
    await call.result()
    assert len(store.kept) == 1 and store.hung == [] and store.closed == [NUMBER]


@arun
async def test_do_not_call_me_again_is_never_an_entry() -> None:
    store = Store()
    call = await Call(parts_for("please do not call me again"), inbound_plan(), number_keeper=keeper(store)).start()
    await call.after_opening()
    await call.say()
    out = await call.result()
    assert out.do_not_call and store.hung == [] and store.kept == [] and store.closed == [NUMBER]


def test_without_keys_nothing_is_kept_and_no_log_line_carries_a_digit(caplog: pytest.LogCaptureFixture) -> None:
    store = Store()
    with caplog.at_level(logging.INFO):
        assert keeper(store, keys=None).keep_not_helped(CALL, "hung_up") is False and store.hung == []
        assert keeper(Store(fails=True)).keep_not_helped(CALL, "hung_up") is False
        assert keeper(store).keep_not_helped(CALL, "hung_up") is True
    assert "9876543210" not in caplog.text and "hung_up kept=" in caplog.text


def test_a_call_refused_because_the_lines_were_busy_is_an_entry_only_with_the_switch() -> None:
    on, off = Store(), Store()
    assert keeper(on).keep_missed(CALL) and [h[4] for h in on.hung] == ["not_through"] and on.kept == []
    assert keeper(off, on=False).keep_missed(CALL) and off.hung == [] and len(off.kept) == 1, "REFUSED_CALLS_RECORD alone: as before"


def test_the_switch_is_off_by_default() -> None:
    assert Settings.model_fields["hung_up_call_back"].default is False


def test_today_says_it_in_plain_words_and_never_that_the_assistant_calls() -> None:
    assert _summary("hung_up", "hung_up|8|1", None) == "A caller hung up after 8 seconds. Call them from your phone, then mark it done."
    assert _summary("hung_up", "hung_up|0|3", None) == "A caller hung up after 1 second. They called 3 times. Call them from your phone, then mark it done."
    assert _summary("hung_up", "not_through|0|1", None).startswith("A caller could not get through.")
    assert "assistant" not in _summary("hung_up", "not_through|0|2", None) and "hung_up" in str(NeedsYouItem.model_fields["kind"].annotation)


def test_the_store_asks_the_two_new_functions_and_only_a_yes_counts() -> None:
    from app.telephony.inbound_store import InboundStore

    asked: list[tuple[str, dict[str, Any]]] = []

    class Fake(InboundStore):
        def __init__(self, answer: Any) -> None:
            self.answer = answer

        def _call(self, name: str, args: dict[str, Any]) -> Any:
            asked.append((name, args))
            return self.answer

    assert Fake({"kept": True}).keep_hung_up(TENANT, CALL, NUMBER, KEYS, OLDER, "hung_up", 8) is True
    assert Fake({"kept": False, "why": "stopped"}).keep_hung_up(TENANT, CALL, NUMBER, KEYS, {}, "hung_up", 8) is False
    Fake({"closed": 1}).close_hung_up(TENANT, NUMBER)
    assert [n for n, _ in asked] == ["phone_hung_up_record", "phone_hung_up_record", "phone_hung_up_served"]
    assert asked[0][1] == {"p_tenant_id": str(TENANT), "p_call_id": str(CALL), "p_phone": NUMBER, "p_keys": KEYS, "p_also": OLDER, "p_why": "hung_up", "p_seconds": 8}
