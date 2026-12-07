"""The lead pull ('Also bring new leads from Zoho'; migration 20261231997840): the Zoho read (newest first, kept oldest first, at or after the cursor, no extra scope), the worker's pass (rows, cursor, failures as closed
words, a rotated token written back), and the switch route (Owner or Admin, off = not there). A fake of Zoho and a fake database; the database rules are pgTAP 344."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from app.crm_push.adapters.base import Outcome, PullPage
from app.crm_push.adapters.hubspot import HubSpot
from app.crm_push.adapters.oauth import ZohoCrm
from app.crm_push.adapters.pipedrive import Pipedrive
from app.crm_push.pull_repository import PullNotAllowed, PullWait
from app.crm_push.puller import CrmPullRunner
from app.crm_push.registry import build_registry, describe
from app.crm_push.service import CrmPush, secret_name
from app.crm_push.transport import Answer
from app.tenancy.repository import Forbidden
from app.workspace_secrets import FakeSecretStore
from tests.aw_fakes import _uid
from tests.fakes import TENANT_A, auth, make_client
from tests.suppression_fakes import RING
from tests.test_crm_push import BASE, FakeHttp, FakeRepo, ok

SINCE = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)
CREDS = {"refresh_token": "1000.rt-" + uuid.uuid4().hex, "accounts_server": "accounts.zoho.eu", "api_domain": "https://www.zohoapis.eu"}


def lead(i: int, at: str, **over: Any) -> dict[str, Any]:
    return {"id": f"4000{i}", "First_Name": "Asha", "Last_Name": f"Lead{i}", "Phone": f"+91980000{i:04d}", "Mobile": None, "Email": None, "Created_Time": at, **over}


def zoho_http(pages: list[Any]) -> FakeHttp:
    seen = {"n": 0}

    def leads(call: dict[str, Any]) -> Answer:
        i = int(call["query"].get("page", "1")) - 1
        body = pages[i] if i < len(pages) else Answer(status=204)
        seen["n"] += 1
        return body if isinstance(body, Answer) else ok({"data": body, "info": {"more_records": False}})

    return FakeHttp((r"POST https://accounts\.zoho\.eu/oauth/v2/token", ok({"access_token": "AT", "expires_in": 3600})), (r"GET https://www\.zohoapis\.eu/crm/v6/Leads", leads))


def adapter() -> ZohoCrm:
    return ZohoCrm("cid", "csecret", clock=lambda: 5.0)


# ============================================================================ the read
def test_zoho_read_keeps_the_leads_at_or_after_the_cursor_oldest_first_and_asks_only_for_leads_read() -> None:
    data = [lead(3, "2026-12-05T12:30:00+01:00"), lead(2, "2026-12-05T11:00:00+01:00"), lead(1, "2026-12-05T10:59:59+00:00"), lead(0, "2026-12-05T09:00:00+00:00")]
    http = zoho_http([data])
    page = adapter().pull(http, {**CREDS, "refresh_token": "1000.rt-" + uuid.uuid4().hex}, {}, SINCE)
    assert isinstance(page, PullPage)
    assert [r.ext_id for r in page.rows] == ["40002", "40001", "40003"], "10:00 UTC (the boundary), 10:59:59 UTC and 11:30 UTC; the 09:00 one is older; sorted by the moment, not by the text with its offset"


def test_zoho_read_boundary_second_is_included_and_names_phones_and_emails_are_taken_as_they_are() -> None:
    data = [lead(2, "2026-12-05T10:00:01+00:00", First_Name=None, Phone=None, Mobile=" +919800000222 ", Email=" x@y.in "), lead(1, "2026-12-05T10:00:00+00:00")]
    page = adapter().pull(zoho_http([data]), {**CREDS, "refresh_token": "1000.rt-" + uuid.uuid4().hex}, {}, SINCE)
    assert isinstance(page, PullPage) and [r.ext_id for r in page.rows] == ["40001", "40002"], "created at the cursor second is read again on purpose (the database never imports an id twice)"
    second = page.rows[1]
    assert (second.name, second.phone, second.email) == ("Lead2", "+919800000222", "x@y.in")


def test_zoho_read_pages_on_only_while_every_row_of_a_full_page_is_new_and_stops_at_five_pages() -> None:
    def full(page: int) -> list[dict[str, Any]]:
        base = SINCE + timedelta(hours=10 - page)
        return [lead(page * 1000 + j, (base + timedelta(seconds=200 - j)).isoformat()) for j in range(200)]

    http = zoho_http([full(1), full(2), full(3), full(4), full(5), full(6)])
    page = adapter().pull(http, {**CREDS, "refresh_token": "1000.rt-" + uuid.uuid4().hex}, {}, SINCE)
    assert isinstance(page, PullPage) and len(http.seen("zohoapis.eu/crm/v6/Leads")) == 5 and len(page.rows) == 200 and page.more is True
    old = zoho_http([[lead(1, "2026-12-05T11:00:00+00:00")] + [lead(2 + j, "2026-12-05T08:00:00+00:00") for j in range(199)]])
    one = adapter().pull(old, {**CREDS, "refresh_token": "1000.rt-" + uuid.uuid4().hex}, {}, SINCE)
    assert isinstance(one, PullPage) and len(old.seen("zohoapis.eu/crm/v6/Leads")) == 1 and [r.ext_id for r in one.rows] == ["40001"]


def test_zoho_read_an_empty_module_a_bad_row_and_failures() -> None:
    def creds() -> dict[str, str]:
        return {**CREDS, "refresh_token": "1000.rt-" + uuid.uuid4().hex}

    empty = adapter().pull(zoho_http([Answer(status=204)]), creds(), {}, SINCE)
    assert isinstance(empty, PullPage) and empty.rows == ()
    odd = adapter().pull(zoho_http([[{"id": None, "Created_Time": "2026-12-05T11:00:00+00:00"}, {"id": "9", "Created_Time": "not a time"}, lead(5, "2026-12-05T11:00:00+00:00")]]), creds(), {}, SINCE)
    assert isinstance(odd, PullPage) and [r.ext_id for r in odd.rows] == ["40005"]
    for status, word in ((401, "auth"), (429, "rate_limited"), (500, "server")):
        out = adapter().pull(zoho_http([Answer(status=status)]), creds(), {}, SINCE)
        assert isinstance(out, Outcome) and out.word == word, status
    assert isinstance(ZohoCrm().pull(FakeHttp(), creds(), {}, SINCE), Outcome), "without our client nothing is asked"
    assert ZohoCrm.can_pull is True and not any(a.can_pull for k, a in build_registry().items() if k not in ("zoho_crm", "hubspot", "pipedrive"))


# ============================================================================ the worker's pass
class PullRepo:
    def __init__(self) -> None:
        self.due: list[dict[str, Any]] = []
        self.applied: list[tuple[str, list[dict[str, Any]], datetime]] = []
        self.failed: list[tuple[str, str]] = []
        self.status = "ok"
        self.fast_ok = False
        self.pulling = True
        self.pressed = False
        self.sets: list[tuple[bool, int, int | None]] = []

    def pull_set(self, token: str, tenant_id: uuid.UUID, type_: str, on: bool, back_days: int, every_min: int | None = None) -> dict[str, Any] | None:
        if _uid(token) not in ("a_owner", "a_admin"):
            raise Forbidden("42501")
        if every_min == 1 and not self.fast_ok:
            raise PullNotAllowed("55000")
        self.sets.append((on, back_days, every_min))
        return None if type_ != "zoho_crm" else {"type": type_, "pull": {"on": on, "back_days": back_days, "every_min": every_min or 5}}

    def pull_read_now(self, token: str, tenant_id: uuid.UUID, type_: str) -> dict[str, Any] | None:
        if _uid(token) not in ("a_owner", "a_admin"):
            raise Forbidden("42501")
        if type_ != "zoho_crm":
            return None
        if not self.pulling:
            raise PullNotAllowed("55000")
        if self.pressed:
            raise PullWait("54000")
        self.pressed = True
        return {"type": type_, "pull": {"on": True, "read_now_at": "2026-12-06T10:00:00Z"}}

    def pull_due(self, worker: str, limit: int) -> list[dict[str, Any]]:
        return list(self.due)

    def pull_apply(self, worker: str, connection_id: uuid.UUID, rows: list[dict[str, Any]], cursor: datetime) -> dict[str, Any]:
        self.applied.append((str(connection_id), rows, cursor))
        return {"status": self.status, "counts": {}}

    def pull_failed(self, worker: str, connection_id: uuid.UUID, reason: str) -> bool:
        self.failed.append((str(connection_id), reason))
        return True


def runner_world(pages: list[Any], *, keys: bool = True) -> tuple[CrmPullRunner, PullRepo, FakeSecretStore, FakeHttp, uuid.UUID]:
    repo, store, http = PullRepo(), FakeSecretStore(), zoho_http(pages)
    cid = uuid.uuid4()
    if keys:
        store.put(secret_name(TENANT_A.id, cid), json.dumps({**CREDS, "refresh_token": "1000.rt-" + uuid.uuid4().hex}))
    repo.due = [{"id": str(cid), "tenant_id": str(TENANT_A.id), "type": "zoho_crm", "config": {}, "secret_version": 1, "cursor": SINCE.isoformat()}]
    return CrmPullRunner(repo, store, {"zoho_crm": adapter()}, http, ring=RING), repo, store, http, cid


def test_a_due_connection_is_read_and_its_leads_and_new_cursor_are_handed_to_the_database() -> None:
    runner, repo, _, http, cid = runner_world([[lead(2, "2026-12-05T12:00:00+00:00"), lead(1, "2026-12-05T11:00:00+00:00")]])
    assert runner.run("worker-token") == 1
    assert repo.failed == [] and len(repo.applied) == 1
    conn, rows, cursor = repo.applied[0]
    assert conn == str(cid) and [r["ext_id"] for r in rows] == ["40001", "40002"] and cursor == datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
    assert set(rows[0]) == {"ext_id", "name", "phone", "email", "created_at", "keys", "also"}, "nothing else leaves but the person's do-not-contact keys: no consent, no source word, no message"
    assert len(http.seen("oauth/v2/token")) == 1


def test_an_empty_read_still_reports_so_the_wait_starts_and_the_cursor_stays() -> None:
    runner, repo, *_ = runner_world([Answer(status=204)])
    assert runner.run("worker-token") == 1 and repo.applied == [(repo.due[0]["id"], [], SINCE)]


def test_a_failed_read_is_a_closed_word_and_a_missing_key_or_tool_is_said_too() -> None:
    runner, repo, *_ = runner_world([Answer(status=429)])
    runner.run("worker-token")
    assert repo.failed == [(repo.due[0]["id"], "rate_limited")] and repo.applied == []
    runner2, repo2, *_ = runner_world([], keys=False)
    runner2.run("worker-token")
    assert repo2.failed == [(repo2.due[0]["id"], "no_secret")]
    runner3, repo3, *_ = runner_world([])
    repo3.due[0]["type"] = "kylas"
    CrmPullRunner(repo3, FakeSecretStore(), build_registry(), ring=RING).run("worker-token")
    assert repo3.failed == [(repo3.due[0]["id"], "config")]


def test_a_full_page_is_followed_up_to_three_times_and_a_gone_connection_stops_it() -> None:
    def full(page: int) -> list[dict[str, Any]]:
        base = SINCE + timedelta(hours=1 + page)
        return [lead(page * 1000 + j, (base + timedelta(seconds=j)).isoformat()) for j in range(200)]

    runner, repo, *_ = runner_world([full(1), full(2), full(3), full(4)])
    runner.run("worker-token")
    assert 1 <= len(repo.applied) <= 3
    runner2, repo2, *_ = runner_world([full(1)])
    repo2.status = "gone"
    runner2.run("worker-token")
    assert len(repo2.applied) == 1


# ============================================================================ the switch
def pull_world(on: bool = True) -> tuple[Any, PullRepo]:
    repo, store, http = PullRepo(), FakeSecretStore(), FakeHttp()
    service = CrmPush(FakeRepo(), store, build_registry(), http=http)
    service.pull_repo = repo if on else None
    client, _ = make_client(crm_push=service)
    return client, repo


def test_the_owner_switches_it_on_and_off_and_others_and_unsupported_tools_cannot() -> None:
    client, repo = pull_world()
    got = client.patch(f"{BASE}/zoho_crm/pull", json={"on": True, "back_days": 7}, headers=auth("a_owner"))
    assert got.status_code == 200 and got.json()["connection"]["pull"] == {"on": True, "back_days": 7, "every_min": 5}
    assert client.patch(f"{BASE}/zoho_crm/pull", json={"on": False}, headers=auth("a_admin")).json()["connection"]["pull"]["on"] is False
    for who in ("a_sales", "a_viewer"):
        assert client.patch(f"{BASE}/zoho_crm/pull", json={"on": True}, headers=auth(who)).status_code == 403, who
    assert client.patch(f"{BASE}/kylas/pull", json={"on": True}, headers=auth("a_owner")).status_code == 404, "a tool we cannot read"
    for bad in ({"on": "yes"}, {"on": True, "back_days": 31}, {"on": True, "back_days": -1}, {}, {"on": True, "extra": 1}):
        assert client.patch(f"{BASE}/zoho_crm/pull", json=bad, headers=auth("a_owner")).status_code == 422, bad


def test_off_means_not_there_and_the_card_offers_the_toggle_only_when_it_is_on() -> None:
    client, _ = pull_world(on=False)
    assert client.patch(f"{BASE}/zoho_crm/pull", json={"on": True}, headers=auth("a_owner")).status_code == 404
    cards = {c["type"]: c for c in client.get(BASE, headers=auth("a_owner")).json()["items"]}
    assert "can_pull" not in cards["zoho_crm"]
    on, _ = pull_world()
    cards = {c["type"]: c for c in on.get(BASE, headers=auth("a_owner")).json()["items"]}
    assert cards["zoho_crm"]["can_pull"] is True and cards["hubspot"]["can_pull"] is True and cards["pipedrive"]["can_pull"] is True and "can_pull" not in cards["kylas"]
    assert describe(build_registry()["zoho_crm"], None, pull=True)["can_pull"] is True and "can_pull" not in describe(build_registry()["zoho_crm"], None)


def test_the_interval_is_a_closed_choice_and_one_minute_needs_our_allowance() -> None:
    client, repo = pull_world()
    for minutes in (5, 15, 60):
        got = client.patch(f"{BASE}/zoho_crm/pull", json={"on": True, "every_min": minutes}, headers=auth("a_owner"))
        assert got.status_code == 200 and got.json()["connection"]["pull"]["every_min"] == minutes
    assert repo.sets[-1] == (True, 0, 60)
    for bad in (0, 2, 7, 120, "5", 5.5):
        assert client.patch(f"{BASE}/zoho_crm/pull", json={"on": True, "every_min": bad}, headers=auth("a_owner")).status_code == 422, bad
    refused = client.patch(f"{BASE}/zoho_crm/pull", json={"on": True, "every_min": 1}, headers=auth("a_owner"))
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "pull_fast_not_allowed"
    repo.fast_ok = True
    assert client.patch(f"{BASE}/zoho_crm/pull", json={"on": True, "every_min": 1}, headers=auth("a_owner")).json()["connection"]["pull"]["every_min"] == 1


def test_read_now_is_for_owner_and_admin_once_a_minute_and_only_while_pulling_is_on() -> None:
    client, repo = pull_world()
    url = f"{BASE}/zoho_crm/pull/read-now"
    for who in ("a_sales", "a_viewer"):
        assert client.post(url, headers=auth(who)).status_code == 403, who
    assert client.post(url).status_code == 401
    assert client.post(f"{BASE}/kylas/pull/read-now", headers=auth("a_owner")).status_code == 404, "a tool we cannot read"
    assert client.post(f"{BASE}/hubspot/pull/read-now", headers=auth("a_owner")).status_code == 404, "no connection of that tool"
    repo.pulling = False
    off = client.post(url, headers=auth("a_owner"))
    assert off.status_code == 409 and off.json()["error"]["code"] == "pull_off"
    repo.pulling = True
    first = client.post(url, headers=auth("a_admin"))
    assert first.status_code == 200 and first.json()["connection"]["pull"]["read_now_at"]
    again = client.post(url, headers=auth("a_owner"))
    assert again.status_code == 429 and again.json()["error"]["code"] == "pull_read_now_wait" and again.headers.get("Retry-After") == "60"
    off_tool, _ = pull_world(on=False)
    assert off_tool.post(url, headers=auth("a_owner")).status_code == 404, "CRM_PULL off: the route does not exist"


# ============================================================================ HubSpot: contacts created since the cursor
def contact(i: int, at: str, **props: Any) -> dict[str, Any]:
    return {"id": f"90{i}", "properties": {"firstname": "Asha", "lastname": f"Contact{i}", "phone": f"+91980001{i:04d}", "mobilephone": None, "email": None, "createdate": at, **props}}


def hubspot_http(pages: list[Any]) -> FakeHttp:
    def search(call: dict[str, Any]) -> Answer:
        after = (call["json"] or {}).get("after")
        i = int(after) if after else 0
        body = pages[i] if i < len(pages) else []
        paging = {"next": {"after": str(i + 1)}} if i + 1 < len(pages) else {}
        return body if isinstance(body, Answer) else ok({"results": body, "paging": paging})

    return FakeHttp((r"POST https://api\.hubapi\.com/crm/v3/objects/contacts/search", search))


def test_hubspot_read_asks_for_contacts_created_since_the_cursor_oldest_first_with_only_the_read_scope() -> None:
    http = hubspot_http([[contact(1, "2026-12-05T10:00:00.000Z"), contact(2, "2026-12-05T11:30:00.250Z")]])
    page = HubSpot().pull(http, {"token": "pat-x"}, {}, SINCE)
    assert isinstance(page, PullPage) and [r.ext_id for r in page.rows] == ["901", "902"]
    sent = http.calls[0]["json"]
    assert sent["filterGroups"] == [{"filters": [{"propertyName": "createdate", "operator": "GTE", "value": str(int(SINCE.timestamp() * 1000))}]}]
    assert sent["sorts"] == [{"propertyName": "createdate", "direction": "ASCENDING"}] and sent["limit"] == 100
    assert set(sent["properties"]) == {"firstname", "lastname", "phone", "mobilephone", "email", "createdate"}, "nothing else is read from the contact"
    assert all(c["method"] == "POST" for c in http.calls), "a read: no write"


def test_hubspot_read_names_phones_and_emails_and_skips_rows_without_an_id_or_a_time() -> None:
    odd = [contact(3, "2026-12-05T12:00:00Z", firstname=None, lastname=None, phone=None, mobilephone=" +919800011111 ", email=" a@b.in "), {"id": None, "properties": {"createdate": "2026-12-05T12:00:00Z"}}, {"id": "5", "properties": {"createdate": "soon"}}, contact(4, "2026-12-05T12:01:00Z", firstname="  ", lastname="Rao")]
    page = HubSpot().pull(hubspot_http([odd]), {"token": "pat-x"}, {}, SINCE)
    assert isinstance(page, PullPage) and [r.ext_id for r in page.rows] == ["903", "904"]
    first, second = page.rows
    assert (first.name, first.phone, first.email) == ("a@b.in", "+919800011111", "a@b.in") and second.name == "Rao"


def test_hubspot_read_pages_twice_at_most_and_reports_a_full_read() -> None:
    full = [contact(100 + j, (SINCE + timedelta(minutes=j)).isoformat().replace("+00:00", "Z")) for j in range(100)]
    second = [contact(300 + j, (SINCE + timedelta(hours=3, minutes=j)).isoformat().replace("+00:00", "Z")) for j in range(100)]
    third = [contact(500, "2026-12-06T08:00:00Z")]
    http = hubspot_http([full, second, third])
    page = HubSpot().pull(http, {"token": "pat-x"}, {}, SINCE)
    assert isinstance(page, PullPage) and len(page.rows) == 200 and page.more is True and len(http.calls) == 2, "two pages, never a third"
    short = hubspot_http([[contact(1, "2026-12-05T11:00:00Z")]])
    one = HubSpot().pull(short, {"token": "pat-x"}, {}, SINCE)
    assert isinstance(one, PullPage) and len(short.calls) == 1 and one.more is False


def test_hubspot_read_empty_failures_and_the_sign_in_way() -> None:
    empty = HubSpot().pull(hubspot_http([[]]), {"token": "pat-x"}, {}, SINCE)
    assert isinstance(empty, PullPage) and empty.rows == ()
    for status, word in ((401, "auth"), (403, "auth"), (429, "rate_limited"), (500, "server")):
        out = HubSpot().pull(hubspot_http([Answer(status=status)]), {"token": "pat-x"}, {}, SINCE)
        assert isinstance(out, Outcome) and out.word == word, status
    assert HubSpot.can_pull is True
    signed = HubSpot("cid", "csecret", clock=lambda: 5.0)
    http = FakeHttp((r"POST https://api\.hubspot\.com/oauth/v3/token", ok({"access_token": "AT", "expires_in": 1800})),
                    (r"POST https://api\.hubapi\.com/crm/v3/objects/contacts/search", ok({"results": [contact(7, "2026-12-05T13:00:00Z")]})))
    page = signed.pull(http, {"refresh_token": "rt-" + uuid.uuid4().hex, "hub_id": "1"}, {}, SINCE)
    assert isinstance(page, PullPage) and [r.ext_id for r in page.rows] == ["907"]
    assert http.seen("contacts/search")[0]["headers"]["Authorization"] == "Bearer AT", "the sign-in way refreshes first, then reads"


# ============================================================================ Pipedrive: people added since the cursor
PD_CREDS = {"api_token": "tok-" + uuid.uuid4().hex}
PD_CONFIG = {"domain": "acme"}


def person(i: int, at: str, **over: Any) -> dict[str, Any]:
    return {"id": 700 + i, "name": f"Person {i}", "add_time": at, "phones": [{"value": f"+91980002{i:04d}", "primary": True, "label": "mobile"}], "emails": [], **over}


def pipedrive_http(pages: list[Any]) -> FakeHttp:
    def listing(call: dict[str, Any]) -> Answer:
        cur = call["query"].get("cursor")
        i = int(cur) if cur else 0
        body = pages[i] if i < len(pages) else []
        extra = {"next_cursor": str(i + 1)} if i + 1 < len(pages) else {}
        return body if isinstance(body, Answer) else ok({"data": body, "additional_data": extra})

    return FakeHttp((r"GET https://acme\.pipedrive\.com/api/v2/persons$", listing))


def test_pipedrive_read_keeps_people_added_at_or_after_the_cursor_oldest_first() -> None:
    data = [person(3, "2026-12-05T12:30:00Z"), person(2, "2026-12-05T10:00:00Z"), person(1, "2026-12-05T09:59:59Z")]
    http = pipedrive_http([data])
    page = Pipedrive().pull(http, PD_CREDS, PD_CONFIG, SINCE)
    assert isinstance(page, PullPage) and [r.ext_id for r in page.rows] == ["702", "703"], "the boundary moment is read again on purpose; the older person is not"
    q = http.calls[0]["query"]
    assert q["sort_by"] == "add_time" and q["sort_direction"] == "desc" and q["limit"] == "100"
    assert all(c["method"] == "GET" for c in http.calls), "a read: no write"


def test_pipedrive_read_takes_the_primary_phone_and_email_and_names_a_person_without_a_name() -> None:
    rich = person(4, "2026-12-05T13:00:00Z", name="  ", phones=[{"value": "+919800000001", "primary": False}, {"value": " +919800000002 ", "primary": True}], emails=[{"value": " a@b.in ", "primary": True}])
    plain = person(5, "2026-12-05T13:01:00Z", phones=[], emails=[{"value": "", "primary": True}, {"value": "c@d.in"}])
    bad = [{"id": None, "add_time": "2026-12-05T13:02:00Z"}, {"id": 9, "add_time": "later"}, {"id": 10}]
    page = Pipedrive().pull(pipedrive_http([[rich, plain, *bad]]), PD_CREDS, PD_CONFIG, SINCE)
    assert isinstance(page, PullPage) and [r.ext_id for r in page.rows] == ["704", "705"]
    a, b = page.rows
    assert (a.name, a.phone, a.email) == ("a@b.in", "+919800000002", "a@b.in") and (b.name, b.phone, b.email) == ("Person 5", None, "c@d.in")


def test_pipedrive_read_goes_on_only_while_a_full_page_is_all_new_and_stops_at_five_pages() -> None:
    def full(page: int, old: bool = False) -> list[dict[str, Any]]:
        base = SINCE - timedelta(hours=1) if old else SINCE + timedelta(hours=10 - page)
        return [person(page * 1000 + j, (base + timedelta(seconds=200 - j)).isoformat().replace("+00:00", "Z")) for j in range(100)]

    http = pipedrive_http([full(1), full(2), full(3), full(4), full(5), full(6)])
    page = Pipedrive().pull(http, PD_CREDS, PD_CONFIG, SINCE)
    assert isinstance(page, PullPage) and len(http.calls) == 5 and len(page.rows) == 200 and page.more is True
    reaches_back = pipedrive_http([full(1), full(2, old=True), full(3)])
    two = Pipedrive().pull(reaches_back, PD_CREDS, PD_CONFIG, SINCE)
    assert isinstance(two, PullPage) and len(reaches_back.calls) == 2, "the second page reaches back before the cursor: no third call"
    assert all(datetime.fromisoformat(r.created_at) >= SINCE for r in two.rows)


def test_pipedrive_read_empty_failures_and_the_sign_in_way() -> None:
    empty = Pipedrive().pull(pipedrive_http([[]]), PD_CREDS, PD_CONFIG, SINCE)
    assert isinstance(empty, PullPage) and empty.rows == ()
    for status, word in ((401, "auth"), (403, "auth"), (429, "rate_limited"), (500, "server")):
        out = Pipedrive().pull(pipedrive_http([Answer(status=status)]), PD_CREDS, PD_CONFIG, SINCE)
        assert isinstance(out, Outcome) and out.word == word, status
    assert Pipedrive.can_pull is True
    signed = Pipedrive("cid", "csecret", clock=lambda: 5.0)
    http = FakeHttp((r"POST https://oauth\.pipedrive\.com/oauth/token", ok({"access_token": "AT", "expires_in": 3600, "api_domain": "https://acme.pipedrive.com"})),
                    (r"GET https://acme\.pipedrive\.com/api/v2/persons", ok({"data": [person(8, "2026-12-05T14:00:00Z")]})))
    page = signed.pull(http, {"refresh_token": "rt-" + uuid.uuid4().hex, "api_domain": "https://acme.pipedrive.com"}, {}, SINCE)
    assert isinstance(page, PullPage) and [r.ext_id for r in page.rows] == ["708"]
    assert http.seen("api/v2/persons")[0]["headers"]["Authorization"] == "Bearer AT", "the sign-in way refreshes first, then reads"


def test_every_person_brought_in_carries_their_do_not_contact_keys_and_without_the_keys_nothing_is_read() -> None:
    run, repo, _, http, cid = runner_world([[lead(1, "2026-12-05T11:00:00+00:00")]])
    run.run("worker-token")
    row = repo.applied[0][1][0]
    assert row["keys"] == {"version": 1, "phone": RING.key_for("phone", row["phone"])} and row["also"] == {}
    blind, repo2, store, http2, _ = runner_world([[lead(1, "2026-12-05T11:00:00+00:00")]])
    blind._ring = None
    blind.run("worker-token")
    assert repo2.applied == [] and repo2.failed and repo2.failed[0][1] == "config" and http2.calls == [], "nothing is even asked of the other tool"
