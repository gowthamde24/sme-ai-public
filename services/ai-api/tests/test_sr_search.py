"""Search for the ⌘K palette (docs/contracts/search.md). The database (pgTAP 173) proves the matching, the role filtering and the timing; here the route: any member, q 2 to 80 characters, the
answer passed through."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

from tests.fakes import TENANT_A, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/search"


class FakeSearch:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.limits: list[int] = []

    def search(self, token: str, tenant_id: uuid.UUID, q: str, limit: int = 5) -> dict[str, Any]:
        self.calls.append(q)
        self.limits.append(limit)
        return {"q": q, "groups": [{"kind": "lead", "items": [{"id": "11111111-1111-4111-8111-111111111111", "title": "Ravi Kumar", "sub": "…3210"}]},
                                   {"kind": "call", "items": [{"id": "22222222-2222-4222-8222-222222222222", "title": "Ravi Kumar", "sub": "Incoming · 27 Nov · …3210"}]}]}


def test_any_member_searches_and_q_is_trimmed() -> None:
    fake = FakeSearch()
    client, _ = make_client(search=fake)
    for user in ("a_owner", "a_admin", "a_sales", "a_viewer"):
        got = client.get(URL, params={"q": "  ravi "}, headers=auth(user))
        assert got.status_code == 200 and got.json()["groups"][0]["kind"] == "lead", user
    assert fake.calls == ["ravi"] * 4


def test_q_must_be_2_to_80_characters() -> None:
    client, _ = make_client(search=FakeSearch())
    short = client.get(URL, params={"q": " r "}, headers=auth("a_owner"))
    assert short.status_code == 422 and short.json()["error"]["code"] == "validation_error" and short.json()["error"]["fields"] == ["q"]
    long = client.get(URL, params={"q": "x" * 81}, headers=auth("a_owner"))
    assert long.status_code == 422 and long.json()["error"]["fields"] == ["q"]
    assert client.get(URL, headers=auth("a_owner")).status_code == 422


def test_another_workspace_and_no_sign_in() -> None:
    client, _ = make_client(search=FakeSearch())
    assert client.get(f"/v1/tenants/{uuid.uuid4()}/search", params={"q": "ravi"}, headers=auth("a_owner")).status_code in (403, 404)
    assert client.get(URL, params={"q": "ravi"}).status_code == 401


def test_each_item_says_its_kind_its_subtitle_and_the_web_path_that_opens_it() -> None:
    client, _ = make_client(search=FakeSearch())
    got = client.get(URL, params={"q": "ravi"}, headers=auth("a_owner")).json()
    lead, call = got["groups"][0]["items"][0], got["groups"][1]["items"][0]
    assert lead["kind"] == "lead" and lead["subtitle"] == "…3210" == lead["sub"] and lead["path"] == f"/app/tenants/{TENANT_A.id}/leads/{lead['id']}"
    assert call["kind"] == "call" and call["path"] == f"/app/tenants/{TENANT_A.id}/calls/{call['id']}" and "98765" not in str(got)


def test_limit_is_one_to_ten_and_five_by_default() -> None:
    fake = FakeSearch()
    client, _ = make_client(search=fake)
    for params in ({"q": "ravi"}, {"q": "ravi", "limit": 1}, {"q": "ravi", "limit": 10}):
        assert client.get(URL, params=params, headers=auth("a_owner")).status_code == 200
    assert fake.limits == [5, 1, 10]
    for bad in (0, 11, -1, "x"):
        assert client.get(URL, params={"q": "ravi", "limit": bad}, headers=auth("a_owner")).status_code == 422, bad


def test_a_person_who_searches_too_fast_is_slowed_down_not_the_others() -> None:
    from app.search import routes

    routes._window = routes.SlidingWindow(3, 60.0)
    client, _ = make_client(search=FakeSearch())
    codes = [client.get(URL, params={"q": "ravi"}, headers=auth("a_owner")).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    refused = client.get(URL, params={"q": "ravi"}, headers=auth("a_owner"))
    assert refused.json()["error"]["code"] == "rate_limited" and int(refused.headers["retry-after"]) >= 1
    assert client.get(URL, params={"q": "ravi"}, headers=auth("a_admin")).status_code == 200   # another person is not affected
    routes._window = routes.SlidingWindow(routes.PER_MINUTE, 60.0)
