"""Google Contacts, one read (app/google_contacts): the consent address, the callback that parks a one-hour token, the ticket that is taken once by the same person, the vCard that comes back for the Files
import (and how that import reads it), the permission revoked at Google every time, and every way it can go wrong. A fake Google; nothing here touches the real one."""

# ruff: noqa: E501

from __future__ import annotations

import dataclasses
import json
import urllib.parse
import uuid
from typing import Any

import httpx
import pytest

from app.crm_push.oauth_connect import Signer
from app.google_contacts.google import (
    SCOPE,
    Contact,
    ContactsError,
    FakeContacts,
    HttpContacts,
    to_vcard,
)
from app.google_contacts.service import GoogleContactsService
from app.lead_sources import reading
from app.workspace_secrets import FakeSecretStore
from tests.fakes import TENANT_A, auth, make_client

T = f"/v1/tenants/{TENANT_A.id}/integrations/google-contacts"
CALLBACK = "/v1/integrations/google-contacts/callback"
KEY = b"c" * 32
PEOPLE = [Contact("Asha Reddy", ("+91 98480 12345", "040 2345 6789"), ("asha@example.test",)), Contact("Ravi, Kumar; Jr", ("98765 43210",), ()), Contact("", (), ("only-mail@example.test",)), Contact("No Way", (), ()),
          Contact("Line\nBreak", ("+00 90000 00001",), ())]


class Clock:
    def __init__(self) -> None:
        self.now = 1_800_000_000.0

    def __call__(self) -> float:
        return self.now


class World:
    def __init__(self, contacts: list[Contact] | None = None) -> None:
        self.clock = Clock()
        self.google = FakeContacts(PEOPLE if contacts is None else contacts)
        self.store = FakeSecretStore()
        self.svc = GoogleContactsService(self.google, self.store, Signer(KEY, clock=self.clock), public_base_url="https://api.example.test", web_base_url="https://web.example.test", clock=self.clock)
        self.client, _ = make_client()
        rt = self.client.app.state.runtime  # type: ignore[attr-defined]
        self.client.app.state.runtime = dataclasses.replace(rt, google_contacts=self.svc)  # type: ignore[attr-defined]

    def call(self, method: str, path: str, user: str | None, body: Any = None) -> Any:
        return self.client.request(method, path, json=body, headers=auth(user) if user else {})

    def start(self, user: str = "a_owner") -> dict[str, str]:
        r = self.call("POST", T + "/start", user)
        assert r.status_code == 200, r.text
        return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(r.json()["authorize_url"]).query).items()}

    def back(self, **over: str) -> Any:
        q = self.start()
        params = {"code": "fake-code-1", "state": q["state"], **over}
        return self.client.get(CALLBACK, params=params, follow_redirects=False)

    @staticmethod
    def where(r: Any) -> dict[str, str]:
        return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(r.headers["location"]).query).items()}


def parked(w: World) -> dict[str, list[str]]:
    """What the store holds apart from the "this sign-in was used" markers (they hold no token and remove themselves)."""
    return {name: values for name, values in w.store.secrets.items() if not name.endswith("-used")}


@pytest.fixture
def w() -> World:
    return World()


# ------------------------------------------------------------------------------------------------ start
def test_start_gives_the_consent_address_for_one_read_only_permission_online_with_pkce(w: World) -> None:
    q = w.start()
    assert q["scope"] == SCOPE == "https://www.googleapis.com/auth/contacts.readonly" and q["access_type"] == "online" and q["redirect_uri"] == "https://api.example.test/v1/integrations/google-contacts/callback"
    assert q["code_challenge"] and w.svc.signer.verify(q["state"]) is not None


def test_only_an_owner_or_an_admin_may_start_or_pull_and_the_start_is_rate_limited(w: World) -> None:
    for user in ("a_sales", "a_viewer", "b_owner"):
        assert w.call("POST", T + "/start", user).status_code in (403, 404), user
        assert w.call("POST", T + "/pull", user, {"ticket": str(uuid.uuid4())}).status_code in (403, 404), user
    assert w.call("POST", T + "/start", None).status_code == 401
    assert w.call("POST", T + "/start", "a_admin").status_code == 200
    assert [w.call("POST", T + "/start", "a_owner").status_code for _ in range(8)].count(429) >= 1


def test_off_means_404_everywhere() -> None:
    client, _ = make_client()
    assert client.post(T + "/start", headers=auth("a_owner")).status_code == 404
    assert client.get(CALLBACK, follow_redirects=False).status_code == 404


# ------------------------------------------------------------------------------------------------ the callback and the ticket
def test_the_callback_parks_a_one_hour_token_and_sends_the_browser_back_with_a_ticket_and_no_token_in_the_address(w: World) -> None:
    r = w.back()
    assert r.status_code == 303 and r.headers["cache-control"] == "no-store"
    q = w.where(r)
    assert q["google_contacts"] == "ready" and uuid.UUID(q["ticket"]) and r.headers["location"].startswith(f"https://web.example.test/app/tenants/{TENANT_A.id}/lead-sources?")
    assert w.google.issued[0] not in r.headers["location"]
    assert w.store.access(w.svc.pending_name(TENANT_A.id, uuid.UUID(q["ticket"]))) is not None


def test_pull_reads_three_fields_once_hands_back_a_vcard_and_revokes_the_permission(w: World) -> None:
    ticket = w.where(w.back())["ticket"]
    got = w.call("POST", T + "/pull", "a_owner", {"ticket": ticket})
    assert got.status_code == 200
    body = got.json()
    assert body["kind"] == "vcard" and body["contacts_read"] == 5 and body["contacts_kept"] == 4 and body["truncated"] is False
    assert w.google.revoked == w.google.issued, "the permission is revoked at Google as the last step"
    assert parked(w) == {}, "the parked token is gone"
    assert w.google.calls.count("list_contacts") == 1
    again = w.call("POST", T + "/pull", "a_owner", {"ticket": ticket})
    assert again.status_code == 422 and again.json()["error"]["code"] == "ticket_invalid"


def test_the_vcard_is_what_the_files_import_reads_and_special_characters_cannot_break_a_card(w: World) -> None:
    ticket = w.where(w.back())["ticket"]
    text = w.call("POST", T + "/pull", "a_owner", {"ticket": ticket}).json()["text"]
    rows = reading.parse_vcard(text)
    names = [r.get("name") for r in rows]
    assert len(rows) == 4 and "Asha Reddy" in names and "No way" not in " ".join(str(n) for n in names)
    asha = next(r for r in rows if r.get("name") == "Asha Reddy")
    assert "98480" in str(asha.get("phone")) and asha.get("email") == "asha@example.test"
    assert text.count("BEGIN:VCARD") == 4 and "\nBreak" not in text, "a line break in a name cannot start a new property"
    assert r"Ravi\, Kumar\; Jr" in text


def test_a_ticket_is_no_use_to_another_person_a_later_time_or_a_made_up_id(w: World) -> None:
    ticket = w.where(w.back())["ticket"]
    assert w.call("POST", T + "/pull", "a_admin", {"ticket": ticket}).json()["error"]["code"] == "ticket_invalid"
    assert parked(w) == {}, "a wrong person burns it"
    ticket = w.where(w.back())["ticket"]
    w.clock.now += 601
    assert w.call("POST", T + "/pull", "a_owner", {"ticket": ticket}).json()["error"]["code"] == "ticket_invalid"
    for junk in ("nope", str(uuid.uuid4())):
        assert w.call("POST", T + "/pull", "a_owner", {"ticket": junk}).status_code == 422
    assert w.call("POST", T + "/pull", "a_owner", {"ticket": "x", "extra": 1}).status_code == 422
    assert w.google.calls.count("list_contacts") == 0, "no contact was ever read for a bad ticket"


@pytest.mark.parametrize(("over", "result"), [({"error": "access_denied"}, "denied"), ({"code": ""}, "denied"), ({"state": "garbage"}, "invalid"), ({"code": "wrong"}, "error")])
def test_every_way_the_callback_can_go_wrong_is_one_closed_word_and_nothing_is_kept(over: dict[str, str], result: str) -> None:
    w = World()
    q = w.where(w.back(**over))
    assert q["google_contacts"] == result and "ticket" not in q and w.store.secrets == {}


def test_a_person_who_unticks_the_permission_gets_nothing_kept_and_the_token_revoked(w: World) -> None:
    w.google.granted_scopes = frozenset({"openid"})
    q = w.where(w.back())
    assert q["google_contacts"] == "missing_scope" and "ticket" not in q and w.store.secrets == {} and w.google.revoked == w.google.issued


def test_a_state_is_good_once_and_only_for_google_contacts(w: World) -> None:
    state = w.start()["state"]
    first = w.client.get(CALLBACK, params={"code": "fake-code-1", "state": state}, follow_redirects=False)
    assert w.where(first)["google_contacts"] == "ready"
    assert w.where(w.client.get(CALLBACK, params={"code": "fake-code-2", "state": state}, follow_redirects=False))["google_contacts"] == "expired"
    foreign = w.svc.signer.sign(TENANT_A.id, uuid.uuid4(), uuid.uuid4(), "zoho_crm")
    assert w.where(w.client.get(CALLBACK, params={"code": "fake-code-3", "state": foreign}, follow_redirects=False))["google_contacts"] == "invalid"


def test_google_refusing_the_read_or_being_down_is_a_plain_error_and_the_permission_is_still_revoked(w: World) -> None:
    ticket = w.where(w.back())["ticket"]
    w.google.fail["list_contacts"] = ContactsError("forbidden", 403)
    got = w.call("POST", T + "/pull", "a_owner", {"ticket": ticket})
    assert got.status_code == 409 and got.json()["error"]["code"] == "google_contacts_refused" and w.google.revoked == w.google.issued
    ticket = w.where(w.back())["ticket"]
    w.google.fail["list_contacts"] = ContactsError("unavailable", 503)
    down = w.call("POST", T + "/pull", "a_owner", {"ticket": ticket})
    assert down.status_code == 503 and down.json()["error"]["code"] == "google_contacts_try_later" and set(w.google.issued) == set(w.google.revoked)


def test_a_very_long_list_is_cut_and_says_so() -> None:
    many = [Contact(f"Person {i}", (f"98{i:08d}",), ()) for i in range(5200)]
    w = World(many)
    got = w.call("POST", T + "/pull", "a_owner", {"ticket": w.where(w.back())["ticket"]}).json()
    assert got["truncated"] is True and got["contacts_kept"] == 5000 and len(got["text"]) <= 550_000 + 200


def test_to_vcard_leaves_out_people_nobody_can_reach_and_cuts_at_the_size_the_import_reads() -> None:
    text, kept, cut = to_vcard([Contact("A", ("1",), ()), Contact("B", (), ())])
    assert (kept, cut) == (1, False) and "FN:A" in text and "FN:B" not in text
    big = [Contact("N" * 200, ("9" * 20,), ("e" * 200 + "@x.test",)) for _ in range(3000)]
    t2, k2, c2 = to_vcard(big)
    assert c2 is True and len(t2) <= 550_000 and k2 < 3000


# ------------------------------------------------------------------------------------------------ the real client
def test_the_real_client_asks_for_three_fields_with_the_token_in_a_header_and_never_a_refresh_token() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        url = str(request.url)
        if url.startswith("https://oauth2.googleapis.com/token"):
            return httpx.Response(200, json={"access_token": "ya29.real", "scope": SCOPE, "expires_in": 3599})
        if url.startswith("https://people.googleapis.com/v1/people/me/connections"):
            if "pageToken=p2" in url:
                return httpx.Response(200, json={"connections": [{"names": [{"displayName": "Second"}], "phoneNumbers": [{"value": "+91 98000 00002"}]}]})
            return httpx.Response(200, json={"connections": [{"names": [{"displayName": "First"}], "phoneNumbers": [{"value": "+91 98000 00001"}], "emailAddresses": [{"value": "f@x.test"}], "photos": [{"url": "x"}]}, "junk"], "nextPageToken": "p2"})
        if url.startswith("https://oauth2.googleapis.com/revoke"):
            return httpx.Response(200)
        return httpx.Response(500)

    g = HttpContacts("cid", "csecret", client=httpx.Client(transport=httpx.MockTransport(handler)))
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(g.authorize_url(state="s", code_challenge="c", redirect_uri="https://api.example.test/cb")).query))
    assert q["access_type"] == "online" and q["scope"] == SCOPE and q["include_granted_scopes"] == "false"
    grant = g.exchange_code("c", "v", "https://api.example.test/cb")
    assert grant.access_token == "ya29.real" and "ya29" not in repr(grant)
    contacts, more = g.list_contacts(grant.access_token)
    assert [c.name for c in contacts] == ["First", "Second"] and more is False
    people = [r for r in seen if r.url.host == "people.googleapis.com"]
    assert all(r.headers["authorization"] == "Bearer ya29.real" for r in people) and "personFields=names%2CphoneNumbers%2CemailAddresses" in str(people[0].url)
    assert "access_token" not in str(people[0].url), "the token is never in the address"
    g.revoke(grant.access_token)
    assert any(r.url.host == "oauth2.googleapis.com" and r.url.path == "/revoke" for r in seen)
    for status, code in ((401, "revoked"), (403, "forbidden"), (503, "unavailable"), (400, "bad_response")):
        bad = HttpContacts("cid", "csecret", client=httpx.Client(transport=httpx.MockTransport(lambda r, s=status: httpx.Response(s, json={}))))
        with pytest.raises(ContactsError) as err:
            bad.list_contacts("tok")
        assert err.value.code == code
    assert json.dumps(repr(g)).count("csecret") == 0
