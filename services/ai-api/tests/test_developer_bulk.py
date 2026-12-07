"""POST /api/v1/leads/bulk (migration 20261231997880): up to 100 leads, each one stored or refused exactly like POST /leads, one idempotency key per item (`bulk:<source_ref>`), the budget of the WHOLE batch taken
first (all or nothing). A fake database; the budget and the suspension rules are pgTAP 348."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

from tests.test_da_developer_api import lead_body, make_key, world
from tests.test_developer_live import enable, live_body, live_key
from tests.test_developer_live import world as live_world

BULK = "/api/v1/leads/bulk"


def post(client: Any, secret: str, leads: Any) -> Any:
    return client.post(BULK, json={"leads": leads}, headers={"Authorization": f"Bearer {secret}"})


def live_ready() -> tuple[Any, Any, str]:
    client, repo = live_world()
    enable(client)
    return client, repo, live_key(client, ["leads:write", "leads:read"])["secret"]


def item(ref: str, phone: str, **over: Any) -> dict[str, Any]:
    return live_body(source_ref=ref, phone=phone, **over)


def test_a_live_batch_stores_each_lead_like_the_single_route_and_refuses_the_bad_one_by_name() -> None:
    client, repo, secret = live_ready()
    got = post(client, secret, [item("r1", "+919800000001"), item("r2", "+919800000002", age=12), item("r3", "+919800000003")])
    assert got.status_code == 200 and got.headers["Stack19-Mode"] == "live"
    body = got.json()
    assert body["counts"] == {"created": 2, "replayed": 0, "duplicate": 0, "refused": 1}
    assert [r["status"] for r in body["results"]] == ["created", "refused", "created"] and [r["index"] for r in body["results"]] == [0, 1, 2]
    assert body["results"][0]["lead"]["source"] == "developer_api" and body["results"][0]["lead"]["mode"] == "live" and body["results"][0]["error"] is None
    bad = body["results"][1]
    assert bad["lead"] is None and bad["error"]["code"] == "sensitive_field_refused" and bad["error"]["fields"] == ["age"] and "12" not in str(bad)
    assert len(repo.live_leads) == 2 and repo.leads == [], "two real leads, nothing in the sandbox"
    refused = [row for row in repo.log if row["action"] == "lead_refused"]
    assert refused and all(row["gate"].startswith("bulk_") for row in refused), "a refusal inside a bulk request is logged with a bulk_ word"
    assert [row["action"] for row in repo.log].count("lead_received") == 2


def test_the_same_batch_again_is_a_safe_retry_and_a_changed_lead_is_a_conflict() -> None:
    client, repo, secret = live_ready()
    first = [item("r1", "+919800000001"), item("r2", "+919800000002")]
    assert post(client, secret, first).json()["counts"]["created"] == 2
    again = post(client, secret, first).json()
    assert again["counts"] == {"created": 0, "replayed": 2, "duplicate": 0, "refused": 0} and len(repo.live_leads) == 2
    changed = post(client, secret, [item("r1", "+919800000001", name="Someone Else")]).json()["results"][0]
    assert changed["status"] == "refused" and changed["error"]["code"] == "idempotency_conflict" and "source_ref" in changed["error"]["message"]


def test_every_item_needs_its_own_source_ref_and_a_ref_twice_in_a_batch_is_refused() -> None:
    client, repo, secret = live_ready()
    leads = [live_body(phone="+919800000001"), item("a" * 91, "+919800000002"), item("same", "+919800000003"), item("same", "+919800000004"), {"name": 5}]
    leads[0].pop("source_ref")
    got = post(client, secret, leads).json()
    assert [r["status"] for r in got["results"]] == ["refused", "refused", "created", "refused", "refused"]
    assert all(r["error"]["code"] == "invalid_lead" and "source_ref" in r["error"]["fields"] for r in got["results"][:2] + [got["results"][3]])
    assert len(repo.live_leads) == 1


def test_the_batch_size_is_one_to_a_hundred_and_the_shape_is_closed() -> None:
    client, repo, secret = live_ready()
    for bad in ([], [item(f"r{i}", "+919800000001") for i in range(101)], "x", [1, 2], None):
        assert post(client, secret, bad).status_code == 422, bad
    assert client.post(BULK, json={"leads": [item("r1", "+919800000001")], "extra": 1}, headers={"Authorization": f"Bearer {secret}"}).status_code == 422
    assert repo.live_leads == {}
    assert post(client, secret, [item(f"r{i}", f"+9198000{i:05d}") for i in range(100)]).json()["counts"]["created"] == 100


def test_the_budget_of_the_whole_batch_is_taken_first_nothing_partial() -> None:
    client, repo, secret = live_ready()
    repo.bulk_cap = 5
    big = post(client, secret, [item(f"b{i}", f"+9198000{i:05d}") for i in range(6)])
    assert big.status_code == 422 and big.json()["error"]["code"] == "bulk_too_large" and big.json()["error"]["limit"] == 5 and repo.live_leads == {}
    assert post(client, secret, [item(f"c{i}", f"+9198001{i:05d}") for i in range(3)]).status_code == 200
    over = post(client, secret, [item(f"d{i}", f"+9198002{i:05d}") for i in range(3)])
    assert over.status_code == 429 and over.json()["error"]["code"] == "rate_limited" and over.headers["Retry-After"] == "23" and over.headers["Stack19-Mode"] == "live"
    assert len(repo.live_leads) == 3, "the refused batch stored nothing"


def test_a_key_that_may_not_write_or_a_paused_workspace_fails_the_whole_request() -> None:
    client, repo = live_world()
    enable(client)
    reader = live_key(client, ["leads:read"])["secret"]
    assert post(client, reader, [item("r1", "+919800000001")]).status_code == 403
    writer = live_key(client, ["leads:write"])["secret"]
    assert post(client, writer, [item("r1", "+919800000001")]).status_code == 200
    repo.live = {"status": "suspended"}
    paused = post(client, writer, [item("r2", "+919800000002")])
    assert paused.status_code == 403 and paused.json()["error"]["code"] == "live_suspended"
    assert client.post(BULK, json={"leads": [item("r1", "+919800000001")]}).status_code == 401


def test_when_the_data_layer_fails_for_one_item_that_item_says_retry_and_the_rest_are_stored() -> None:
    from app.tenancy.repository import UpstreamError

    client, repo, secret = live_ready()
    real = repo.live_lead_create

    def flaky(worker: str, key_hash: str, idem_key: str, body_sha: str, lead: dict[str, Any]) -> dict[str, Any]:
        if idem_key == "bulk:r2":
            raise UpstreamError("down")
        out: dict[str, Any] = real(worker, key_hash, idem_key, body_sha, lead)
        return out

    repo.live_lead_create = flaky
    got = post(client, secret, [item("r1", "+919800000001"), item("r2", "+919800000002"), item("r3", "+919800000003")]).json()
    assert [r["status"] for r in got["results"]] == ["created", "refused", "created"] and got["results"][1]["error"]["code"] == "live_leads_unavailable"
    repo.live_lead_create = real
    assert post(client, secret, [item("r1", "+919800000001"), item("r2", "+919800000002"), item("r3", "+919800000003")]).json()["counts"] == {"created": 1, "replayed": 2, "duplicate": 0, "refused": 0}


def test_a_test_key_can_send_a_batch_into_the_sandbox_with_the_same_shape() -> None:
    client, repo = world()
    secret = make_key(client, ["leads:write"])["secret"]
    leads = [{**lead_body("+919800000001"), "source_ref": "t1"}, {**lead_body("+919800000002"), "source_ref": "t2", "consent": {"given": False}}, {**lead_body("+919800000001"), "source_ref": "t3"}]
    got = post(client, secret, leads)
    assert got.status_code == 200 and got.headers["Stack19-Mode"] == "test"
    body = got.json()
    assert [r["status"] for r in body["results"]] == ["created", "refused", "duplicate"] and body["results"][1]["error"]["code"] == "consent_required"
    assert body["counts"] == {"created": 1, "replayed": 0, "duplicate": 1, "refused": 1} and len(repo.leads) == 1
    assert post(client, secret, leads[:1]).json()["counts"]["replayed"] == 1


def test_a_live_key_still_cannot_start_a_call_and_the_route_has_no_call_path() -> None:
    client, repo, secret = live_ready()
    got = post(client, secret, [item("r1", "+919800000001", goal="call now")]).json()
    assert got["results"][0]["status"] == "refused" and got["results"][0]["error"]["code"] == "invalid_lead", "unknown fields are refused, nothing is started"


def test_a_listed_number_inside_a_batch_is_refused_by_name_and_the_rest_are_stored() -> None:
    client, repo, secret = live_ready()
    real = repo.live_lead_create

    def listed(worker: str, key_hash: str, idem_key: str, body_sha: str, lead: dict[str, Any]) -> dict[str, Any]:
        assert lead["keys"]["phone"], "every item carries its do-not-contact key"
        if idem_key == "bulk:r2":
            return {"status": "blocked", "reason": "opted_out"}
        out: dict[str, Any] = real(worker, key_hash, idem_key, body_sha, lead)
        return out

    repo.live_lead_create = listed
    got = post(client, secret, [item("r1", "+919800000001"), item("r2", "+919800000002"), item("r3", "+919800000003")]).json()
    assert [r["status"] for r in got["results"]] == ["created", "refused", "created"] and got["results"][1]["error"]["code"] == "do_not_contact" and got["results"][1]["lead"] is None
