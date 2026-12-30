"""fast-reads (30 Dec 2026, planner's decision): the numbers page shows the STORED verification (business_kyc.shown_as): no VoiceLink wait on each load or poll; one bounded live check per shop per
5 minutes so an open state never dead-ends; buying, attaching and paying keep the live check."""

# ruff: noqa: E501

from __future__ import annotations

import threading
import time
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.business_kyc import service as kyc_service
from app.tenancy.repository import Forbidden

TENANT = uuid.UUID("11111111-1111-4111-8111-111111111111")


# ======================================================================================== the numbers page's stored verification
class Store:
    def __init__(self, state: str | None, forbidden: bool = False) -> None:
        self.state, self.forbidden = state, forbidden

    def get(self, token: str, tenant_id: uuid.UUID) -> Any:
        if self.forbidden:
            raise Forbidden("x")
        return None if self.state is None else {"client_id": 77, "state": self.state, "reason": None}


def service_with(state: str | None, live: Any, forbidden: bool = False) -> Any:
    svc = kyc_service.BusinessKycService(Store(state, forbidden), SimpleNamespace(), return_url="https://example.test")  # type: ignore[arg-type]
    calls = {"n": 0}

    def status(token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        calls["n"] += 1
        answer: dict[str, Any] = live()
        return answer

    svc.status = status  # type: ignore[method-assign]
    return svc, calls


@pytest.fixture(autouse=True)
def _fresh_memory() -> Any:
    kyc_service._SHOWN_CHECKED.clear()
    kyc_service._SHOWN_VERIFIED.clear()
    yield
    kyc_service._SHOWN_CHECKED.clear()
    kyc_service._SHOWN_VERIFIED.clear()


def test_a_verified_or_closed_or_missing_row_never_asks_voicelink() -> None:
    for state, expected in (("verified", (True, True)), ("stuck", (True, False)), ("rejected", (True, False)), (None, (False, False))):
        svc, calls = service_with(state, lambda: pytest.fail("no live check"))
        assert svc.shown_as("tok", TENANT) == expected and calls["n"] == 0


@pytest.mark.parametrize("state", ["created", "in_progress", "submitted"])
def test_an_open_state_gets_one_live_check_per_shop_per_five_minutes(state: str) -> None:
    answer = {"state": "in_progress"}
    svc, calls = service_with(state, lambda: dict(answer))
    assert svc.shown_as("tok", TENANT) == (True, False) and calls["n"] == 1
    answer["state"] = "verified"
    assert svc.shown_as("tok", TENANT) == (True, False) and calls["n"] == 1, "within 5 minutes: the stored state, no second live call"
    kyc_service._SHOWN_CHECKED[TENANT] -= kyc_service.LIVE_CHECK_EVERY_S + 1
    assert svc.shown_as("tok", TENANT) == (True, True) and calls["n"] == 2


def test_a_slow_live_check_answers_the_stored_state_within_the_short_wait() -> None:
    release = threading.Event()
    svc, calls = service_with("submitted", lambda: (release.wait(10), {"state": "verified"})[1])
    started = time.monotonic()
    got = svc.shown_as("tok", TENANT)
    took = time.monotonic() - started
    release.set()
    assert got == (True, False) and took < kyc_service.LIVE_CHECK_WAIT_S + 1.0


def test_a_failing_live_check_answers_the_stored_state() -> None:
    def boom() -> dict[str, Any]:
        raise RuntimeError("voicelink down")

    svc, _ = service_with("in_progress", boom)
    assert svc.shown_as("tok", TENANT) == (True, False)


def test_a_member_who_may_not_read_the_verification_gets_forbidden_as_before() -> None:
    svc, _ = service_with("submitted", lambda: {"state": "verified"}, forbidden=True)
    with pytest.raises(Forbidden):
        svc.shown_as("tok", TENANT)


def test_the_numbers_list_uses_the_stored_state_and_buying_keeps_the_live_check() -> None:
    from app.numbers.service import list_numbers

    svc, calls = service_with("verified", lambda: pytest.fail("no live check"))
    repo = SimpleNamespace(listing=lambda token, tid: [{"number": "+919800000001", "state": "calls_on"}])
    rows = list_numbers(repo, svc, "tok", TENANT, live=True)
    assert rows[0]["state"] == "calls_on" and rows[0]["takes_real_calls"] is True and calls["n"] == 0
    open_svc, _ = service_with("submitted", lambda: {"state": "in_progress"})
    rows = list_numbers(repo, open_svc, "tok", TENANT, live=True)
    assert rows[0]["state"] == "kyc_pending" and rows[0]["takes_real_calls_reason"] == "kyc_pending"
    import inspect

    assert "shown_as" not in inspect.getsource(kyc_service.BusinessKycService.client_for), "buying, attaching and paying keep the live check"



# ---------------------------------------------------------------------------------------- review follow-ups (30 Dec 2026)
def test_a_live_verified_answer_is_shown_for_the_window_even_when_it_could_not_be_stored() -> None:
    """An Admin's live check says verified but may not store it (403): the next loads in the window still show verified, without another live call."""
    svc, calls = service_with("submitted", lambda: {"state": "verified"})   # the stored row stays 'submitted'
    assert svc.shown_as("tok", TENANT) == (True, True) and calls["n"] == 1
    assert svc.shown_as("tok", TENANT) == (True, True) and calls["n"] == 1
    kyc_service._SHOWN_VERIFIED[TENANT] -= kyc_service.LIVE_CHECK_EVERY_S + 1
    kyc_service._SHOWN_CHECKED[TENANT] -= kyc_service.LIVE_CHECK_EVERY_S + 1
    assert svc.shown_as("tok", TENANT) == (True, True) and calls["n"] == 2, "after the window: one new live check"


def test_a_pool_that_is_shut_down_answers_the_stored_state_never_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from concurrent.futures import ThreadPoolExecutor

    closed = ThreadPoolExecutor(max_workers=1)
    closed.shutdown()
    monkeypatch.setattr(kyc_service, "_LIVE_POOL", closed)
    svc, _ = service_with("in_progress", lambda: {"state": "verified"})
    assert svc.shown_as("tok", TENANT) == (True, False)


def test_checks_that_never_started_are_dropped_after_the_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    from concurrent.futures import ThreadPoolExecutor

    pool = ThreadPoolExecutor(max_workers=1)
    monkeypatch.setattr(kyc_service, "LIVE_CHECK_WAIT_S", 0.2)
    monkeypatch.setattr(kyc_service, "_LIVE_POOL", pool)
    release = threading.Event()
    hung, _ = service_with("submitted", lambda: (release.wait(5), {"state": "in_progress"})[1])
    hung.shown_as("tok", TENANT)   # takes the only thread and hangs
    queued = []
    for i in range(10):
        other = uuid.UUID(int=1000 + i)
        svc, calls = service_with("submitted", lambda: {"state": "verified"})
        assert svc.shown_as("tok", other) == (True, False)
        queued.append(calls)
    release.set()
    pool.shutdown(wait=True)
    assert all(c["n"] == 0 for c in queued), "the ten checks that waited behind the hung one were cancelled, not run later"
