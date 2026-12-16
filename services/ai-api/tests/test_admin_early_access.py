"""Staff console, "Early access requests" (GET /v1/admin/early-access-requests): the route exists only with the console on, the database's coded refusals are the usual API errors, the page marker round-trips, the answer has no phone, e-mail or key, and
the limits are 1 to 50. The rules themselves (staff row, role, second factor, session, the log line, no personal contact data) are pgTAP 363."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest

from app.admin.service import (
    AdminService,
    NotStaffError,
    SecondFactorRequiredError,
    SessionEndedError,
)
from tests.fakes import auth, make_client

NOW = datetime(2026, 12, 9, 6, 0, tzinfo=UTC)
URL = "/v1/admin/early-access-requests"


def entry(n: int) -> dict[str, Any]:
    return {"id": str(uuid.UUID(int=n)), "name": f"Person {n}", "business_type": "textiles", "city": "Dharmavaram", "language": "te", "created_at": NOW.isoformat(), "hello_sent": n % 2 == 0}


class FakeRepo:
    def __init__(self, fail: Exception | None = None, rows: int = 3, more: bool = False) -> None:
        self.fail = fail
        self.rows = rows
        self.more = more
        self.calls: list[tuple[int, tuple[str, uuid.UUID] | None]] = []

    def early_access_requests(self, token: str, limit: int, after: tuple[str, uuid.UUID] | None) -> dict[str, Any]:
        self.calls.append((limit, after))
        if self.fail:
            raise self.fail
        items = [entry(n) for n in range(1, self.rows + 1)]
        return {"items": items, "next": {"after_at": NOW.isoformat(), "after_id": str(uuid.UUID(int=self.rows))} if self.more else None, "total": 7, "hello_pending": 2,
                "by_business_type": [{"key": "textiles", "count": 4}, {"key": "other", "count": 3}], "by_language": [{"key": "te", "count": 5}, {"key": "hi", "count": 2}]}


def world(repo: FakeRepo) -> Any:
    client, _ = make_client(admin=AdminService(repo))  # type: ignore[arg-type]
    return client


def test_the_route_does_not_exist_unless_the_console_is_on() -> None:
    client, _ = make_client()
    assert client.get(URL, headers=auth("a_owner")).status_code == 404
    assert client.get(URL).status_code == 401   # and a request without a login is refused first


def test_the_answer_holds_the_people_the_counters_and_never_a_contact_detail() -> None:
    repo = FakeRepo()
    r = world(repo).get(URL, headers=auth("a_owner"))
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"items", "next_cursor", "total", "hello_pending", "by_business_type", "by_language"}
    assert set(body["items"][0]) == {"id", "name", "business_type", "city", "language", "created_at", "hello_sent", "status"}
    assert [i["hello_sent"] for i in body["items"]] == [False, True, False]
    assert body["total"] == 7 and body["hello_pending"] == 2 and body["next_cursor"] is None
    assert body["by_business_type"][0] == {"key": "textiles", "count": 4} and body["by_language"][1] == {"key": "hi", "count": 2}
    assert repo.calls == [(50, None)]


def test_a_database_answer_with_a_phone_or_an_email_is_refused_not_passed_on() -> None:
    class Leaky(FakeRepo):
        def early_access_requests(self, token: str, limit: int, after: tuple[str, uuid.UUID] | None) -> dict[str, Any]:
            got = super().early_access_requests(token, limit, after)
            got["items"][0]["phone"] = "+910000000000"
            return got
    with pytest.raises(Exception, match="phone"):
        AdminService(Leaky()).early_access_requests("t", 50, None)  # type: ignore[arg-type]


def test_the_page_marker_round_trips_and_a_bad_one_is_refused() -> None:
    repo = FakeRepo(more=True)
    client = world(repo)
    first = client.get(URL + "?limit=3", headers=auth("a_owner")).json()
    assert first["next_cursor"]
    client.get(URL + f"?limit=3&cursor={first['next_cursor']}", headers=auth("a_owner"))
    assert repo.calls[-1] == (3, (NOW.isoformat(), uuid.UUID(int=3)))
    for bad in ("not-a-cursor", "e30"):   # not a marker at all; an empty object
        r = client.get(URL + f"?cursor={bad}", headers=auth("a_owner"))
        assert r.status_code == 422 and r.json()["error"]["code"] == "bad_cursor", bad


def test_a_page_is_one_to_fifty() -> None:
    client = world(FakeRepo())
    for limit, status in ((1, 200), (50, 200), (0, 422), (51, 422), (-1, 422)):
        assert client.get(URL + f"?limit={limit}", headers=auth("a_owner")).status_code == status, limit
    assert client.get(URL + "?cursor=" + "x" * 401, headers=auth("a_owner")).status_code == 422


def test_there_is_no_search_on_personal_fields_and_no_write_route() -> None:
    repo = FakeRepo()
    client = world(repo)
    client.get(URL + "?q=asha&name=asha&city=pune&phone=98", headers=auth("a_owner"))
    assert repo.calls == [(50, None)]   # unknown query words change nothing: the database function takes only the page size and the marker
    for method in ("post", "put", "patch", "delete"):
        assert getattr(client, method)(URL, headers=auth("a_owner")).status_code in (404, 405), method


@pytest.mark.parametrize(("exc", "status", "code"), [(NotStaffError("SM941"), 403, "not_staff"), (SecondFactorRequiredError("SM942"), 403, "second_factor_required"), (SessionEndedError("SM943"), 401, "session_ended")])
def test_the_databases_refusals_become_clear_api_errors(exc: Exception, status: int, code: str) -> None:
    r = world(FakeRepo(fail=exc)).get(URL, headers=auth("a_owner"))
    assert r.status_code == status and r.json()["error"]["code"] == code
