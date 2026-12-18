# ruff: noqa: E501
"""A number counts as switched on only after a WORKING call leg (18 Dec 2026): a tried, failed or 503 call proves nothing (a dead number produced exactly those events on production)."""

from __future__ import annotations

from typing import Any

from app.telephony.voicelink_routes import _activate_numbers, _audio_refused, working_leg


def leg(sip: Any) -> dict[str, Any]:
    return {"legType": "A", "sipStatus": sip}


def test_initiated_failed_and_a_503_completion_do_not_activate() -> None:
    assert not working_leg("call.initiated", {"call": {"status": "initiated"}})
    assert not working_leg("call.failed", {"call": {"status": "no-answer"}})
    assert not working_leg("call.completed", {"call": {"status": "no-answer"}, "legs": [leg(503)]})
    assert not working_leg("call.ended", {"call": {"status": "ended"}})
    assert not working_leg("call.completed", {"call": {}, "legs": []})


def test_an_answered_call_and_a_completed_one_with_sip_200_do_activate() -> None:
    assert working_leg("call.answered", {"call": {"status": "completed"}})
    assert working_leg("call.completed", {"call": {}, "legs": [leg(200)]})
    assert working_leg("call.completed", {"call": {}, "legs": [leg(503), leg("200")]}), "any one working leg is proof"
    assert working_leg("call.completed", {"call": {}, "legs": {"a": leg(200)}}), "legs as an object"


class Store:
    def __init__(self) -> None:
        self.marked: list[str] = []
        self.audio: list[str] = []

    def number_activated(self, number: str) -> None:
        self.marked.append(number)

    def number_audio_refused(self, number: str) -> None:
        self.audio.append(number)


class Service:
    def __init__(self) -> None:
        self.store = Store()


def test_the_numbers_of_a_working_call_are_marked_once_each_in_one_shape() -> None:
    service = Service()
    _activate_numbers(service, "919429390517", "+919429390517", "9876543210", None, "not a number")   # type: ignore[arg-type]
    assert sorted(service.store.marked) == ["+919429390517", "+919876543210"]


def test_a_failing_write_never_raises() -> None:
    class Broken:
        def number_activated(self, number: str) -> None:
            raise RuntimeError("down")

    class Svc:
        store = Broken()

    _activate_numbers(Svc(), "919429390517")   # type: ignore[arg-type]


def test_audio_that_is_not_alaw_is_reported_for_the_called_line_only() -> None:
    service = Service()
    _audio_refused(service, "919429390517")   # type: ignore[arg-type]
    _audio_refused(service, None)   # type: ignore[arg-type]
    assert service.store.audio == ["+919429390517"]
