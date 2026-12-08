"""Salesforce rotates refresh tokens (the External Client App setting 'update token rotation', locked on, 5 Dec 2026): a refresh may answer with a NEW refresh token and then the old one is dead, and a link idle for
30 days or revoked answers invalid_grant. The adapter adopts the new token in the keys it was given; the worker and the Test route write the changed keys back as the secret's next version before anything else
uses them; invalid_grant is the closed reason `auth` (the business connects again). A fake of the other tool; no network."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from typing import Any

from app.crm_push.adapters.oauth import Salesforce
from app.crm_push.service import save_rotated, secret_name
from app.crm_push.transport import Answer
from app.workspace_secrets import FakeSecretStore
from tests.fakes import TENANT_A
from tests.test_crm_push import MAPS, FakeHttp, call_record, ok, runner_world

WORKER = "worker-token"


def sf_creds(refresh: str = "rt-old") -> dict[str, str]:
    return {"refresh_token": refresh, "instance_url": "https://myshop.my.salesforce.com", "login_host": "login.salesforce.com"}


def sf_http(refresh_answer: Any) -> FakeHttp:
    return FakeHttp((r"POST https://login.salesforce.com/services/oauth2/token", refresh_answer), (r"GET .*/query", ok({"records": []})), (r"POST .*sobjects/Lead$", ok({"id": "00Q1", "success": True}, 201)),
                    (r"POST .*sobjects/Task", ok({"id": "T1"}, 201)), (r"GET .*/limits", ok({})))


def test_a_rotated_refresh_token_is_adopted_and_used_for_the_next_refresh() -> None:
    a = Salesforce("cid", "csecret", clock=lambda: 5.0)
    creds = sf_creds("rt-" + uuid.uuid4().hex)
    old = creds["refresh_token"]
    http = sf_http(ok({"access_token": "AT1", "refresh_token": "rt-new-1"}))
    assert a.push(http, creds, {}, MAPS["salesforce"], call_record()).ok
    assert creds["refresh_token"] == "rt-new-1" and creds["instance_url"] == "https://myshop.my.salesforce.com", "only the refresh token changed"
    assert http.seen("oauth2/token")[0]["form"]["refresh_token"] == old
    again = Salesforce("cid", "csecret", clock=lambda: 5.0 + 4000)   # the access token has expired: the NEW refresh token is the one sent
    http2 = sf_http(ok({"access_token": "AT2"}))
    assert again.test(http2, creds, {}, {}).ok and http2.seen("oauth2/token")[0]["form"]["refresh_token"] == "rt-new-1"


def test_an_answer_without_a_refresh_token_or_with_the_same_one_changes_nothing() -> None:
    a = Salesforce("cid", "csecret", clock=lambda: 5.0)
    for answer in (ok({"access_token": "A"}), ok({"access_token": "A", "refresh_token": "SAME"}), ok({"access_token": "A", "refresh_token": ""}), ok({"access_token": "A", "refresh_token": 5})):
        creds = sf_creds("SAME" if "SAME" in str(answer.body) else "rt-" + uuid.uuid4().hex)
        before = dict(creds)
        assert a.test(sf_http(answer), creds, {}, {}).ok and creds == before, answer.body


def test_invalid_grant_is_auth_so_the_business_connects_again_and_nothing_is_saved() -> None:
    a = Salesforce("cid", "csecret", clock=lambda: 5.0)
    creds = sf_creds("rt-" + uuid.uuid4().hex)
    before = dict(creds)
    got = a.test(sf_http(Answer(status=400, body={"error": "invalid_grant", "error_description": "expired access/refresh token"})), creds, {}, {})
    assert (got.ok, got.word) == (False, "auth") and creds == before
    other = a.test(sf_http(Answer(status=400, body={"error": "invalid_client_id"})), sf_creds("rt-" + uuid.uuid4().hex), {}, {})
    assert (other.ok, other.word) == (False, "rejected"), "any other refusal keeps its own word"


def test_save_rotated_writes_the_next_version_only_when_something_changed() -> None:
    store = FakeSecretStore()
    tid, cid = TENANT_A.id, uuid.uuid4()
    name = secret_name(tid, cid)
    store.put(name, json.dumps(sf_creds("rt-old")))
    same = sf_creds("rt-old")
    assert save_rotated(store, tid, cid, same, dict(same)) is False and json.loads(store.access(name) or "{}")["refresh_token"] == "rt-old"
    assert save_rotated(store, tid, cid, same, sf_creds("rt-new")) is True
    assert json.loads(store.access(name) or "{}") == sf_creds("rt-new"), "the whole key set is written back, only the refresh token differs"


def test_the_worker_saves_the_rotated_token_even_when_the_push_fails_afterwards() -> None:
    http = FakeHttp((r"POST https://login.salesforce.com/services/oauth2/token", ok({"access_token": "AT", "refresh_token": "rt-new-w"})), (r"GET .*/query", Answer(status=500)))
    runner, repo, store, _, _ = runner_world(http)
    cid = uuid.uuid4()
    repo.conns["salesforce"] = {**repo.conns["hubspot"], "id": str(cid), "type": "salesforce", "mapping": MAPS["salesforce"], "events": ["lead.created"]}
    store.put(secret_name(TENANT_A.id, cid), json.dumps(sf_creds("rt-w-" + uuid.uuid4().hex)))
    repo.queue(type_="salesforce", event="lead.created", data={"lead": {"id": "l1", "contact": {"name": "Asha Reddy", "phone": "+919800000001", "email": "a@x.in"}}})
    runner._adapters["salesforce"] = Salesforce("cid", "csecret", clock=lambda: 5.0)
    assert runner.run(WORKER) == 1
    assert repo.recorded[0][1] is False and repo.recorded[0][3] == "server", "the push itself failed"
    assert json.loads(store.access(secret_name(TENANT_A.id, cid)) or "{}")["refresh_token"] == "rt-new-w", "but the new refresh token was saved first"


def test_the_test_route_saves_a_rotated_token_too() -> None:
    from app.crm_push.registry import build_registry
    from app.crm_push.service import CrmPush
    from tests.fakes import auth, make_client
    from tests.test_crm_push import BASE, FakeRepo

    repo, store = FakeRepo(), FakeSecretStore()
    http = sf_http(ok({"access_token": "AT", "refresh_token": "rt-new-t"}))
    registry = build_registry()
    registry["salesforce"] = Salesforce("cid", "csecret", clock=lambda: 5.0)
    client, _ = make_client(crm_push=CrmPush(repo, store, registry, http=http))
    cid = uuid.uuid4()
    repo.conns["salesforce"] = {"tenant": TENANT_A.id, "id": str(cid), "type": "salesforce", "config": {}, "mapping": MAPS["salesforce"], "events": ["lead.created"], "active": True, "secret_version": 1}
    store.put(secret_name(TENANT_A.id, cid), json.dumps(sf_creds("rt-t-" + uuid.uuid4().hex)))
    got = client.post(f"{BASE}/salesforce/test", headers=auth("a_owner"))
    assert got.status_code == 200 and got.json()["ok"] is True
    assert json.loads(store.access(secret_name(TENANT_A.id, cid)) or "{}")["refresh_token"] == "rt-new-t"
