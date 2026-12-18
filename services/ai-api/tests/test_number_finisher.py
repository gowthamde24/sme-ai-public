# ruff: noqa: E501
"""The worker's finisher (18 Dec 2026): a bought number that did not finish is carried to the end by itself, never twice, never buying, and ends in "needs_team" / "released" in the time the spec says. Fake VoiceLink, fake database."""

from __future__ import annotations

from typing import Any

from app.numbers.buyer import BuyerSettings
from app.numbers.finisher import NEEDS_TEAM_AFTER_MIN, RELEASE_AFTER_MIN, NumberFinisher
from tests.test_number_routing import ADDRESS, NUMBER, Fake


class FakeRpc:
    def __init__(self, stuck: list[dict[str, Any]]) -> None:
        self.stuck, self.calls = stuck, []   # type: ignore[var-annotated]

    def call(self, token: str, function: str, args: dict[str, Any]) -> Any:
        self.calls.append((function, args))
        return self.stuck if function == "number_claims_stuck" else None

    def names(self) -> list[str]:
        return [f for f, _ in self.calls]


def item(state: str = "mapped", age: int = 5, client: int | None = 6488, team: int | None = None) -> dict[str, Any]:
    return {"id": "11111111-1111-1111-1111-111111111111", "tenant_id": "22222222-2222-2222-2222-222222222222", "number": NUMBER, "kind": "mobile", "state": state, "age_minutes": age, "needs_team_minutes": team, "attempts": 1, "client_id": client}


def buyer() -> BuyerSettings:
    return BuyerSettings(client_id=5879, bot_id=1362, shared_client_id=5879, address_for=lambda: ADDRESS)


def test_a_stuck_number_is_finished_attached_and_nothing_is_bought() -> None:
    fake, rpc = Fake(did_client=6488), FakeRpc([item()])
    result = NumberFinisher(fake.api(), buyer(), rpc).run("t")
    assert result.attached == 1
    assert rpc.names() == ["number_claims_stuck", "number_claim_progress", "number_claim_attach_system"]
    assert next(a for f, a in rpc.calls if f == "number_claim_progress")["p_state"] == "routed"
    assert fake.writes("/reseller/purchase") == 0 and len(fake.bots) == 1 and len(fake.routings) == 1


def test_the_same_purchase_twice_makes_no_second_bot_or_routing() -> None:
    fake = Fake(did_client=6488)
    NumberFinisher(fake.api(), buyer(), FakeRpc([item()])).run("t")
    NumberFinisher(fake.api(), buyer(), FakeRpc([item()])).run("t")
    assert len(fake.bots) == 1 and len(fake.routings) == 1


def test_a_refusal_keeps_it_waiting_with_a_closed_reason_until_24_hours() -> None:
    fake, rpc = Fake(did_client=6488, bot_create_fails=True), FakeRpc([item(age=10)])
    result = NumberFinisher(fake.api(), buyer(), rpc).run("t")
    assert result.waiting == 1 and result.attached == 0
    progress = next(a for f, a in rpc.calls if f == "number_claim_progress")
    assert progress["p_state"] == "mapped" and progress["p_reason"] == "bot_failed"
    assert "number_claim_attach_system" not in rpc.names()


def test_after_24_hours_it_becomes_needs_team() -> None:
    fake, rpc = Fake(did_client=6488, routing_fails=True), FakeRpc([item(age=NEEDS_TEAM_AFTER_MIN)])
    result = NumberFinisher(fake.api(), buyer(), rpc).run("t")
    assert result.needs_team == 1
    assert next(a for f, a in rpc.calls if f == "number_claim_progress")["p_state"] == "needs_team"


def test_a_purchase_without_a_business_client_goes_to_the_team_not_to_a_guess() -> None:
    rpc = FakeRpc([item(client=None, age=NEEDS_TEAM_AFTER_MIN)])
    assert NumberFinisher(Fake().api(), buyer(), rpc).run("t").needs_team == 1


def test_after_3_days_the_money_goes_back_and_the_number_is_released() -> None:
    fake, rpc = Fake(), FakeRpc([item(state="needs_team", age=RELEASE_AFTER_MIN + 600, team=RELEASE_AFTER_MIN)])
    fake_release_calls: list[Any] = []
    inner = fake.handler

    def handler(request: Any) -> Any:
        if request.url.path.endswith("/reseller/did/release"):
            fake_release_calls.append(request)
            import httpx

            return httpx.Response(200, json={"data": {"released_did_numbers": [NUMBER.lstrip("+")], "invalid_did_numbers": []}, "status": True})
        return inner(request)

    fake.handler = handler   # type: ignore[method-assign]
    result = NumberFinisher(fake.api(), buyer(), rpc).run("t")
    assert result.released == 1 and rpc.names() == ["number_claims_stuck", "number_claim_release_system"]
    assert len(fake_release_calls) == 1


def test_one_bad_purchase_does_not_stop_the_next() -> None:
    bad = {"state": "mapped"}   # no id: unreadable
    rpc = FakeRpc([bad, item()])
    assert NumberFinisher(Fake(did_client=6488).api(), buyer(), rpc).run("t").attached == 1


def test_a_purchase_with_the_team_for_less_than_3_days_is_tried_again_not_released() -> None:
    rpc = FakeRpc([item(state="needs_team", age=RELEASE_AFTER_MIN + 600, team=60, client=None)])
    result = NumberFinisher(Fake().api(), buyer(), rpc).run("t")
    assert result.released == 0 and "number_claim_release_system" not in rpc.names()


def test_if_voicelink_cannot_be_reached_the_money_is_not_given_back_and_the_purchase_stays_with_the_team() -> None:
    import httpx

    fake = Fake()
    inner = fake.handler

    def handler(request: Any) -> Any:
        if request.url.path.endswith("/reseller/did/release"):
            return httpx.Response(500)
        return inner(request)

    fake.handler = handler   # type: ignore[method-assign]
    rpc = FakeRpc([item(state="needs_team", age=RELEASE_AFTER_MIN + 600, team=RELEASE_AFTER_MIN)])
    result = NumberFinisher(fake.api(), buyer(), rpc).run("t")
    assert result.released == 0 and result.needs_team == 1
    assert "number_claim_release_system" not in rpc.names()
    progress = next(a for f, a in rpc.calls if f == "number_claim_progress")
    assert progress["p_state"] == "needs_team" and progress["p_reason"] == "release_failed"
