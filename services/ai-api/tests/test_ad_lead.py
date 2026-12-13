"""The "Lead" event of the early-access form for Meta's Conversions API (docs/contracts/ad-measurement.md). No network: the sender's client is a mock transport."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

import httpx
import pytest

from app.dpdp.ad_lead import AdLeadSender, build_sender, parse_ad, phone_digits
from app.dpdp.runtime import DpdpRuntime
from app.integrations.policy import PolicyVersions
from tests.dq_fakes import FakeDpdpRepository
from tests.fakes import make_client
from tests.test_dq_dpdp import GOOD_WAITLIST

AD = {"consent": True, "event_id": "ev-0123456789", "page_url": "https://example.test/early?email=sita@example.test#x", "user_agent": "Mozilla/5.0 (test)", "fbp": "fb.1.1700000000000.123456789"}
HOSTS = frozenset({"example.test"})
FORM = {**GOOD_WAITLIST, "email": "Sita.Devi@Example.test", "notice_version": "2026-12-11"}


def world(privacy: str = "2026-12-11", **kw: Any) -> tuple[Any, FakeDpdpRepository, DpdpRuntime]:
    repo = FakeDpdpRepository()
    runtime = DpdpRuntime(repo, **kw)
    client, _ = make_client(dpdp=runtime, policies=PolicyVersions("2026-12-11", privacy))
    return client, repo, runtime


def sender(sent: list[httpx.Request], status: int = 200, fail: bool = False, test_code: str | None = None) -> AdLeadSender:
    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        if fail:
            raise httpx.ConnectTimeout("slow")
        return httpx.Response(status, json={"events_received": 1})

    return AdLeadSender("123456789012345", "tok-secret", graph_version="v25.0", test_event_code=test_code, client=httpx.Client(transport=httpx.MockTransport(handler)), clock=lambda: 1_800_000_000.0, site_hosts=HOSTS)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_off_by_default_the_notice_says_nothing_and_the_field_is_accepted_and_ignored() -> None:
    client, repo, runtime = world()
    assert runtime.ad_lead is None and "ad_measurement" not in client.get("/v1/privacy/notice").json()
    assert client.post("/v1/public/waitlist", json={**FORM, "ad_measurement": AD}).status_code == 201


def test_a_new_entry_with_consent_sends_one_event_with_hashed_contacts_and_nothing_else() -> None:
    sent: list[httpx.Request] = []
    client, _, _ = world(ad_lead=sender(sent))
    assert client.get("/v1/privacy/notice").json()["ad_measurement"] == "meta"
    assert client.post("/v1/public/waitlist", json={**FORM, "ad_measurement": AD}).status_code == 201
    assert len(sent) == 1
    request = sent[0]
    assert str(request.url) == "https://graph.facebook.com/v25.0/123456789012345/events" and request.headers["authorization"] == "Bearer tok-secret"
    assert json.loads(request.content) == {"data": [{"event_name": "Lead", "event_time": 1_800_000_000, "event_id": "ev-0123456789", "action_source": "website", "event_source_url": "https://example.test/early",
                                                      "user_data": {"client_user_agent": "Mozilla/5.0 (test)", "em": [_sha("sita.devi@example.test")], "ph": [_sha("919876543210")], "fbp": "fb.1.1700000000000.123456789"}}]}
    assert client.post("/v1/public/waitlist", json={**FORM, "ad_measurement": AD}).status_code == 200 and len(sent) == 1, "a repeat is not a new lead"


@pytest.mark.parametrize("ad", [None, {**AD, "consent": False}, {**AD, "consent": "true"}, {**AD, "event_id": "short"}, {**AD, "page_url": "http://example.test/"}, {**AD, "page_url": "https://elsewhere.example/x"}, {**AD, "page_url": "https://example.test.evil.example/"}, {**AD, "user_agent": " "}, "yes", [1], {}, {"consent": True, "unknown": {"deep": 1}}])
def test_without_consent_or_with_a_bad_field_nothing_is_sent_and_the_sign_up_still_works(ad: Any) -> None:
    sent: list[httpx.Request] = []
    client, _, _ = world(ad_lead=sender(sent))
    assert client.post("/v1/public/waitlist", json={**FORM, "ad_measurement": ad}).status_code == 201
    assert sent == []


def test_a_bad_click_id_is_left_out_not_refused() -> None:
    got = parse_ad({**AD, "fbc": "not a cookie", "fbp": 7}, HOSTS)
    assert got is not None and got.fbc is None and got.fbp is None


@pytest.mark.parametrize(("status", "fail"), [(500, False), (400, False), (200, True)])
def test_a_failing_send_never_fails_the_sign_up_and_the_log_names_nobody(status: int, fail: bool, caplog: pytest.LogCaptureFixture) -> None:
    sent: list[httpx.Request] = []
    client, _, _ = world(ad_lead=sender(sent, status=status, fail=fail, test_code="TEST1"))
    with caplog.at_level(logging.DEBUG):
        assert client.post("/v1/public/waitlist", json={**FORM, "ad_measurement": AD}).status_code == 201
    assert len(sent) == 1 and json.loads(sent[0].content)["test_event_code"] == "TEST1"
    logs = caplog.text.lower()
    assert "ad_lead" in logs
    for secret in ("sita", "98765", "tok-secret", "mozilla", "ev-0123456789", _sha("919876543210")):
        assert secret not in logs


def test_phone_numbers_get_the_country_code_or_are_not_sent() -> None:
    assert [phone_digits(p) for p in ("+91 98765 43210", "98765 43210", "098765-43210", "919876543210", "0091 98765 43210", "+44 20 7946 0958")] == ["919876543210"] * 5 + ["442079460958"]
    assert [phone_digits(p) for p in (None, "", "12345 67890", "2079460958")] == [None] * 4


def test_the_sender_needs_the_switch_and_both_values() -> None:
    full: dict[str, Any] = {"dataset_id": "123456789012345", "access_token": "t", "graph_version": "v25.0"}
    assert build_sender(on=True, **full) is not None
    assert build_sender(on=False, **full) is None
    for missing in ({"dataset_id": None}, {"dataset_id": "abc"}, {"access_token": " "}):
        assert build_sender(on=True, **{**full, **missing}) is None


def _joined_with(repo: FakeDpdpRepository) -> list[dict[str, Any]]:
    return [args[0] for name, args in repo.calls if name == "waitlist_join"]


def test_the_tick_is_stored_with_the_entry_only_when_it_counts() -> None:
    client, repo, _ = world(ad_lead=sender([]))
    client.post("/v1/public/waitlist", json={**FORM, "ad_measurement": AD})
    client.post("/v1/public/waitlist", json={**FORM, "phone": "+91 90000 11111", "email": None})
    assert [a.get("p_ad_measurement") for a in _joined_with(repo)] == [True, None]
    off, repo_off, _ = world()
    off.post("/v1/public/waitlist", json={**FORM, "ad_measurement": AD})
    assert "p_ad_measurement" not in _joined_with(repo_off)[0], "a database without the new argument is served as before"


def test_under_an_older_privacy_notice_nothing_is_asked_stored_or_sent() -> None:
    sent: list[httpx.Request] = []
    client, repo, _ = world(privacy="2026-12-02", ad_lead=sender(sent))
    assert "ad_measurement" not in client.get("/v1/privacy/notice").json()
    assert client.post("/v1/public/waitlist", json={**FORM, "notice_version": "2026-12-02", "ad_measurement": AD}).status_code == 201
    assert sent == [] and "p_ad_measurement" not in _joined_with(repo)[0]


def test_the_event_carries_the_time_of_the_sign_up_even_when_it_is_sent_later() -> None:
    sent: list[httpx.Request] = []
    ticks = iter([1_800_000_000, 1_800_000_900])   # the second reading is the moment of the send
    one = sender(sent)
    one._clock = lambda: next(ticks)
    client, _, _ = world(ad_lead=one)
    assert client.post("/v1/public/waitlist", json={**FORM, "ad_measurement": AD}).status_code == 201
    assert json.loads(sent[0].content)["data"][0]["event_time"] == 1_800_000_000
