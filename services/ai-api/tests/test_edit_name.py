"""A name the shop put right (owner, 27 Dec 2026: "sometimes assistant might hear it wrong"): the calls show it, the assistant says it. Made-up names only."""

# ruff: noqa: E501
from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

import httpx

from app.rpc_base import RpcClient
from app.telephony import caller_memory as cm
from app.telephony.repository import PostgrestCallsRepository
from app.telephony.service import CallsService, _name, _who
from tests.fakes import TENANT_A, auth
from tests.test_ph_calls_api import NOW, URL, FakeCallsRepo, client, row

HEARD, SAVED = uuid.uuid4(), uuid.uuid4()


class Repo(FakeCallsRepo):
    def __init__(self, broken: bool = False) -> None:
        super().__init__()
        self.rows = {HEARD: row(HEARD, direction="inbound", sandbox=False, contact_id=None, lead_id=None, contact_name=None, contact_phone=None, captured={"name": "Suneeta", "caller_ending": "998"}),
                     SAVED: row(SAVED, sandbox=False, contact_name="Ravi Kumar", captured={"name": "Ravee"})}
        self.broken = broken
        self.asked: list[list[uuid.UUID]] = []

    def corrected_names(self, token: str, tenant_id: uuid.UUID, call_ids: Sequence[uuid.UUID]) -> dict[str, str]:
        self.asked.append(list(call_ids))
        if self.broken:
            raise RuntimeError("down")
        return {str(HEARD): "Sunitha"}


def test_the_corrected_name_comes_before_the_one_that_was_heard_and_after_the_saved_one() -> None:
    heard = {"captured": {"name": "Suneeta", "caller_ending": "998"}}
    assert _who(heard) == "Suneeta" and _who({**heard, "corrected_name": " Sunitha "}) == "Sunitha" == _name({**heard, "corrected_name": "Sunitha"})
    assert _who({**heard, "corrected_name": "Sunitha", "contact_name": "Lakshmi"}) == "Lakshmi"
    assert _who({"captured": {"caller_number": "hidden"}, "corrected_name": "Sunitha"}) == "Sunitha", "also for a caller who hid their number"
    assert _who({**heard, "corrected_name": " "}) == "Suneeta"


def test_the_list_and_the_other_screens_show_it_and_only_nameless_calls_are_asked_about() -> None:
    repo = Repo()
    items = client(repo).get(URL, headers=auth("a_owner")).json()["items"]
    assert [i["who"] for i in items] == ["Sunitha", "Ravi Kumar"] and items[0]["name"] == "Sunitha" and repo.asked == [[HEARD]]
    assert CallsService(repo, clock=lambda: NOW).names("t", TENANT_A.id, [HEARD, SAVED]) == {HEARD: "Sunitha", SAVED: "Ravi Kumar"}


def test_names_that_cannot_be_read_never_break_the_list() -> None:
    assert [i["who"] for i in client(Repo(broken=True)).get(URL, headers=auth("a_owner")).json()["items"]] == ["Suneeta", "Ravi Kumar"]


def test_the_opened_call_shows_it_and_says_who_is_saved() -> None:
    repo = Repo()
    repo.rows[HEARD]["correction"] = {"summary": None, "captured": {"name": "Sunitha"}, "note": None, "corrected_at": NOW.isoformat()}
    c = client(repo)
    heard, saved = (c.get(f"{URL}/{i}", headers=auth("a_sales")).json() for i in (HEARD, SAVED))
    assert heard["who"] == heard["name"] == "Sunitha" and heard["captured"]["name"] == "Suneeta" and heard["contact_id"] is None, "what was heard is kept"
    assert saved["who"] == "Ravi Kumar" and saved["contact_id"] == repo.rows[SAVED]["contact_id"]


def test_the_names_are_read_with_the_persons_own_token_and_only_from_their_workspace() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=[{"id": str(HEARD), "name": "Sunitha"}, {"id": str(SAVED), "name": None}])

    repo = PostgrestCallsRepository("http://db.test", "anon")
    repo._rpc = RpcClient("http://db.test", "anon", client=httpx.Client(base_url="http://db.test", transport=httpx.MockTransport(handler)))
    assert repo.corrected_names("tok", TENANT_A.id, [HEARD, SAVED]) == {str(HEARD): "Sunitha"}
    q: Any = seen[0].url.params
    assert seen[0].method == "GET" and seen[0].headers["authorization"] == "Bearer tok" and q["tenant_id"] == f"eq.{TENANT_A.id}" and q["id"] == f"in.({HEARD},{SAVED})"


def test_the_assistant_says_the_name_as_the_shop_wrote_it() -> None:
    def told(name: str, *said: str) -> str | None:
        found = cm.from_row({"known": True, "name": name, "said": list(said), "visits": [], "talks": []})
        return found.name if found else None

    assert told("Sunitha", "Suneeta") == "Sunitha" and told("Sunitha Reddy", "Suneetha Reddy") == "Sunitha Reddy"
    assert told("Sunitha Fraud", "Suneeta") == "Sunitha", "a remark of the shop is still never said"
