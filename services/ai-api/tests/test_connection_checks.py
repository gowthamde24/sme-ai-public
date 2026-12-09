"""A connected tool's stored key and its sign-in are touched only for a request the account may make (app/crm_push/routes.py)."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest

from app.crm_push.registry import build_registry
from app.crm_push.service import CrmPush, secret_name
from app.tenancy.repository import MfaRequired
from app.workspace_secrets import FakeSecretStore
from tests.fakes import TENANT_A, auth, make_client
from tests.test_crm_push import BASE, KEY, FakeRepo, connect


class Security:
    def __init__(self, on: bool) -> None:
        self.on = on

    def account_security(self, token: str) -> dict[str, Any]:
        return {"second_factor_on": self.on}


class CheckedRepo(FakeRepo):
    """The database refuses a save or a change when the sign-in is not enough (app.require_aal2)."""

    refuse = False

    def connection_save(self, *args: Any, **kwargs: Any) -> Any:
        if self.refuse:
            raise MfaRequired("SM306")
        return super().connection_save(*args, **kwargs)

    def connection_update(self, *args: Any, **kwargs: Any) -> Any:
        if self.refuse:
            raise MfaRequired("SM306")
        return super().connection_update(*args, **kwargs)


def world(*, second_factor: bool = False) -> tuple[Any, CheckedRepo, FakeSecretStore]:
    repo, store = CheckedRepo(), FakeSecretStore()
    client, _ = make_client(crm_push=CrmPush(repo, store, build_registry()), workspace=Security(second_factor))
    return client, repo, store


def stored(store: FakeSecretStore, repo: CheckedRepo) -> dict[str, str]:
    return dict(json.loads(store.access(secret_name(TENANT_A.id, uuid.UUID(repo.conns["hubspot"]["id"]))) or "{}"))


def test_a_refused_change_leaves_the_stored_key_as_it_was() -> None:
    client, repo, store = world()
    assert connect(client).status_code == 200
    repo.refuse = True
    r = client.put(f"{BASE}/hubspot", json={"credentials": {"token": KEY + "other"}}, headers=auth("a_owner"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "mfa_required"
    assert stored(store, repo) == {"token": KEY}


def test_a_refused_first_connection_stores_nothing() -> None:
    client, repo, store = world()
    repo.refuse = True
    assert connect(client).status_code == 403
    assert not repo.conns and not store.secrets


@pytest.mark.parametrize("method,path,body", [("put", "/hubspot", {"credentials": {"token": KEY}}), ("post", "/zoho_crm/connect/start", None)])
def test_a_session_without_the_second_step_is_asked_for_it_first(method: str, path: str, body: Any) -> None:
    client, repo, store = world(second_factor=True)
    r = getattr(client, method)(f"{BASE}{path}", **({"json": body} if body else {}), headers=auth("a_owner", aal="aal1"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "mfa_required", r.text
    assert not repo.conns and not store.secrets
    r = getattr(client, method)(f"{BASE}{path}", **({"json": body} if body else {}), headers=auth("a_owner", aal="aal2"))
    assert r.status_code != 403, r.text


def test_the_zoho_ticket_is_new_and_not_a_part_of_what_the_starting_page_holds() -> None:
    from tests import test_crm_oauth_connect as zoho

    client, _, _, _, oauth, _ = zoho.world()
    assert oauth is not None
    state = zoho.state_of(zoho.start(client))
    parsed = oauth.signer.verify(state)
    assert parsed is not None
    ticket = zoho.where(zoho.callback(client, code="c", state=state, **{"accounts-server": "https://accounts.zoho.in"}))[1]["ticket"]
    assert ticket != str(parsed.nonce)
    early = client.put(f"{BASE}/zoho_crm", json={"credentials": {"ticket": str(parsed.nonce)}}, headers=auth("a_owner"))
    assert early.status_code == 422 and early.json()["error"]["code"] == "ticket_invalid"
    assert client.put(f"{BASE}/zoho_crm", json={"credentials": {"ticket": ticket}}, headers=auth("a_owner")).status_code == 200
    assert zoho.where(zoho.callback(client, code="c", state=state, **{"accounts-server": "https://accounts.zoho.in"}))[1]["result"] == "expired"


def test_the_contacts_ticket_is_new_too() -> None:
    from tests.test_google_contacts import CALLBACK, T, World

    w = World()
    state = w.start()["state"]
    parsed = w.svc.signer.verify(state)
    assert parsed is not None
    ticket = w.where(w.client.get(CALLBACK, params={"code": "fake-code-1", "state": state}, follow_redirects=False))["ticket"]
    assert ticket != str(parsed.nonce)
    assert w.call("POST", T + "/pull", "a_owner", {"ticket": str(parsed.nonce)}).status_code == 422
    assert w.call("POST", T + "/pull", "a_owner", {"ticket": ticket}).status_code == 200
    assert w.where(w.client.get(CALLBACK, params={"code": "fake-code-1", "state": state}, follow_redirects=False))["google_contacts"] == "expired"


@pytest.mark.parametrize("host", ["other.example/@.freshsales.io", "other.example/a.freshsales.io", "other.example?x=.freshsales.io", "other.example#.freshsales.io", "other.example\\.freshsales.io", "other.example%2F.freshsales.io", "a b.freshsales.io",
                                  "https://other.example/x.freshsales.io", "acme.freshsales.io:8443"])
def test_an_account_address_is_a_plain_host_name_of_the_vendor(host: str) -> None:
    from app.crm_push.adapters.freshsales import Freshsales
    from app.crm_push.adapters.selldo import SellDo

    assert Freshsales().check({}, {"host": host}) == "config"
    assert SellDo().check({}, {"host": host.replace("freshsales.io", "sell.do")}) == "config"


def test_a_real_account_address_still_passes() -> None:
    from app.crm_push.adapters.freshsales import Freshsales
    from app.crm_push.adapters.selldo import SellDo

    for host in ("acme.freshsales.io", "acme.myfreshworks.com", "https://Acme.freshsales.io/"):
        assert Freshsales().check({}, {"host": host}) is None, host
    assert SellDo().check({}, {"host": "app.sell.do"}) is None


def test_an_answer_that_never_ends_is_given_up(monkeypatch: pytest.MonkeyPatch) -> None:
    import time

    import httpx

    from app.crm_push import transport

    class Slowly(httpx.SyncByteStream):
        def __iter__(self) -> Any:
            for _ in range(200):
                time.sleep(0.02)
                yield b"x"

    def late_headers(request: httpx.Request) -> httpx.Response:
        time.sleep(1.5)
        return httpx.Response(200, json={})

    monkeypatch.setattr(transport, "TOTAL_S", 0.3, raising=False)
    for handler in (lambda request: httpx.Response(200, stream=Slowly()), late_headers):
        http = transport.GuardedHttp(resolver=lambda host, port: ["93.184.216.34"], transport=httpx.MockTransport(handler))
        began = time.monotonic()
        answer = http.request("GET", "https://acme.freshsales.io/x")
        assert answer.error == "timeout" and not answer.ok and time.monotonic() - began < 1.2


def test_a_cell_sent_through_the_sheet_script_is_always_plain_text() -> None:
    from app.crm_push.adapters.sheets import COLUMNS, GoogleSheets
    from app.crm_push.fields import record_from
    from app.crm_push.transport import Answer

    sent: list[dict[str, Any]] = []

    class Http:
        def request(self, method: str, url: str, **kw: Any) -> Answer:
            sent.append(kw.get("json_body") or {})
            return Answer(status=200, body={"ok": True})

    rec = record_from("call.completed", "evt_1", {"lead": {"name": "=1+2", "phone": "+919848012345", "email": "@x"}, "source": "-5", "call": {"summary": "+SUM(A1)"}})
    assert GoogleSheets().push(Http(), {"script_url": "https://script.google.com/macros/s/aaaaaaaaaaaaaaaaaaaaaaaa/exec", "word": "w"}, {}, dict(COLUMNS), rec).ok
    values = sent[0]["values"]
    assert values["Name"] == "'=1+2" and values["Phone"] == "'+919848012345" and values["Stack19 ref"] == "evt_1"
    assert values and all(v[:1] not in "=+-@\t\r" for v in values.values())
