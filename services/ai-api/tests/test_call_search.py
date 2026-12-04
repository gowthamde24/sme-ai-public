"""Search the words said on calls (docs/contracts/calls-search.md): who may, the body, the bounds, the answer shape, the rate-limit word, and that the query is never logged."""

# ruff: noqa: E501
from __future__ import annotations

import logging
import uuid
from typing import Any

import pytest

from app.telephony.live import LiveCalls
from app.telephony.repository import SearchTooOften
from app.telephony.service import CallsService
from tests.fakes import TENANT_A, auth, make_client
from tests.test_ph_calls_api import NOW, FakeCallsRepo


def client(repo: FakeCallsRepo, enabled: bool = True) -> Any:
    c, _ = make_client(calls=CallsService(repo, clock=lambda: NOW, takeover_allowed=True, search_enabled=enabled), live_calls=LiveCalls())
    return c

URL = f"/v1/tenants/{TENANT_A.id}/calls/search"
CALL = str(uuid.uuid4())
ANSWER = {
    "items": [{"call_id": CALL, "created_at": "2026-12-02T10:00:00Z", "direction": "inbound", "status": "completed", "language": "te", "duration_s": 74, "contact_id": None, "contact_name": None,
               "matches": [{"i": 0, "who": "caller", "t": 1.5, "text": "మీ దగ్గర చీరలు ఉన్నాయా", "text_en": "do you have sarees"}], "more_matches": 0}],
    "has_more": False, "limited": False, "next_offset": None,
}


class Repo(FakeCallsRepo):
    def __init__(self) -> None:
        super().__init__()
        self.asked: list[tuple[Any, ...]] = []
        self.fail: Exception | None = None

    def search(self, token: str, tenant_id: Any, q: str, who: str, direction: str, limit: int, offset: int) -> dict[str, Any]:
        if self.fail:
            raise self.fail
        self.asked.append((q, who, direction, limit, offset))
        return ANSWER


def test_owner_and_admin_search_and_everybody_else_is_refused() -> None:
    repo = Repo()
    c = client(repo)
    for who in ("a_owner", "a_admin"):
        got = c.post(URL, json={"q": "చీర"}, headers=auth(who))
        assert got.status_code == 200 and got.json() == ANSWER, who
        assert got.headers["cache-control"] == "no-store"
    for who in ("a_sales", "a_viewer"):
        assert c.post(URL, json={"q": "చీర"}, headers=auth(who)).status_code == 403, who
    assert len(repo.asked) == 2 and repo.asked[0] == ("చీర", "any", "any", 10, 0)


def test_it_is_a_body_and_not_a_url_and_the_options_are_passed() -> None:
    repo = Repo()
    c = client(repo)
    assert c.get(URL + "?q=silk", headers=auth("a_owner")).status_code in (404, 405, 422)   # no GET: the words never sit in a URL
    c.post(URL, json={"q": "  silk saree ", "who": "caller", "direction": "inbound", "limit": 25, "offset": 500}, headers=auth("a_owner"))
    assert repo.asked == [("silk saree", "caller", "inbound", 25, 500)]


@pytest.mark.parametrize("body", [{}, {"q": "a"}, {"q": "x" * 81}, {"q": "silk", "limit": 0}, {"q": "silk", "limit": 26}, {"q": "silk", "offset": 501}, {"q": "silk", "offset": -1},
                                  {"q": "silk", "who": "assistant"}, {"q": "silk", "direction": "both"}, {"q": "silk", "extra": 1}, {"q": 5}])
def test_bad_bodies_are_refused_before_the_database(body: dict[str, Any]) -> None:
    repo = Repo()
    assert client(repo).post(URL, json=body, headers=auth("a_owner")).status_code == 422
    assert repo.asked == []


def test_too_many_searches_in_a_minute_is_429_with_its_own_word() -> None:
    repo = Repo()
    repo.fail = SearchTooOften()
    got = client(repo).post(URL, json={"q": "silk"}, headers=auth("a_owner"))
    assert got.status_code == 429 and got.json()["error"]["code"] == "search_too_often"


def test_the_words_searched_for_are_never_logged(caplog: pytest.LogCaptureFixture) -> None:
    repo = Repo()
    with caplog.at_level(logging.DEBUG):
        client(repo).post(URL, json={"q": "kanjivaram"}, headers=auth("a_owner"))
    assert "kanjivaram" not in " ".join(r.getMessage() for r in caplog.records)


def test_it_is_a_404_while_the_flag_is_off() -> None:
    repo = Repo()
    c = client(repo, enabled=False)
    assert c.post(URL, json={"q": "silk"}, headers=auth("a_owner")).status_code == 404 and repo.asked == []
