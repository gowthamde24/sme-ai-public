"""WhatsApp provider connections (docs/contracts/wa-provider-connectors.md): 404 while off, roles and the second factor, a key is never returned, a provider whose own switch is off is not available, the checklist, delete."""

# ruff: noqa: E501

from __future__ import annotations

import json
from typing import Any

from app.connector_vault import ConnectorVault, secret_name
from app.wa_providers.service import ProviderService
from app.workspace_secrets import FakeSecretStore
from tests.fakes import TENANT_A, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/wa-providers"
KEY = "ik_live_1234567890abcdef"
SECRET = "-".join(["interakt", "hook", "0123456789"])   # assembled: a made-up value, not a real secret


def world(*on: str) -> tuple[Any, FakeSecretStore]:
    store = FakeSecretStore()
    service = ProviderService(ConnectorVault(store), frozenset(on))
    client, _ = make_client(wa_providers=service)
    return client, store


def test_while_the_flag_is_off_every_route_is_404() -> None:
    client, _ = make_client()
    assert client.get(URL, headers=auth("a_owner")).status_code == 404
    assert client.put(f"{URL}/interakt", json={"api_key": KEY}, headers=auth("a_owner")).status_code == 404
    assert client.delete(f"{URL}/interakt", headers=auth("a_owner")).status_code == 404


def test_the_list_has_five_providers_and_only_the_switched_on_built_ones_are_available() -> None:
    client, _ = world("interakt")
    got = client.get(URL, headers=auth("a_owner")).json()["providers"]
    assert [(p["provider"], p["available"], p["status"]) for p in got] == [("interakt", True, "not_connected"), ("aisensy", False, "not_connected"), ("wati", False, "not_connected"), ("gupshup", False, "not_connected"), ("other", False, "not_connected")]
    assert got[0]["capabilities"] == {"send_template": True, "receive_messages": False, "delivery_status": False}, "the inbound side is not built: no promise of it"
    assert "Growth" in got[0]["plan_note"] and got[1]["plan_note"].startswith("Sending only")
    assert [c["id"] for c in got[0]["checklist"]] == ["provider_autoreply_off", "webhook_set"] and [c["id"] for c in got[1]["checklist"]] == ["provider_autoreply_off"]


def test_roles_and_the_second_factor() -> None:
    client, store = world("interakt", "aisensy")
    assert client.get(URL, headers=auth("a_admin")).status_code == 200
    for user in ("a_sales", "a_viewer"):
        assert client.get(URL, headers=auth(user)).status_code == 403
    body = {"api_key": KEY}
    assert client.put(f"{URL}/interakt", json=body, headers=auth("a_owner", aal="aal1")).status_code == 403
    for user in ("a_admin", "a_sales", "a_viewer"):
        assert client.put(f"{URL}/interakt", json=body, headers=auth(user)).status_code == 403, user
        assert client.delete(f"{URL}/interakt", headers=auth(user)).status_code == 403, user
    assert store.access(secret_name(TENANT_A.id, "interakt")) is None


def test_a_stored_key_is_never_shown_back_only_its_last_four() -> None:
    client, store = world("interakt")
    got = client.put(f"{URL}/interakt", json={"api_key": KEY, "webhook_secret": SECRET}, headers=auth("a_owner"))
    assert got.status_code == 200
    p = got.json()["provider"]
    assert (p["status"], p["key_last4"]) == ("connected", "cdef") and p["connected_at"]
    shown = client.get(URL, headers=auth("a_owner")).text + got.text
    assert KEY not in shown and SECRET not in shown and "1234567890" not in shown
    kept = json.loads(store.access(secret_name(TENANT_A.id, "interakt")) or "{}")
    assert kept["api_key"] == KEY and kept["webhook_secret"] == SECRET, "the secrets store holds them"


def test_a_second_put_keeps_what_was_not_sent_and_the_checklist() -> None:
    client, store = world("interakt")
    client.put(f"{URL}/interakt", json={"api_key": KEY, "webhook_secret": SECRET}, headers=auth("a_owner"))
    client.put(f"{URL}/interakt/checklist", json={"id": "provider_autoreply_off", "done": True}, headers=auth("a_admin"))
    client.put(f"{URL}/interakt", json={"api_key": KEY.replace("cdef", "9999")}, headers=auth("a_owner"))
    kept = json.loads(store.access(secret_name(TENANT_A.id, "interakt")) or "{}")
    assert kept["webhook_secret"] == SECRET and kept["checklist"] == {"provider_autoreply_off": True} and kept["api_key"].endswith("9999")


def test_bad_input_is_a_closed_422() -> None:
    client, store = world("interakt", "aisensy")
    for provider, body in (("interakt", {"api_key": "has a space in it"}), ("interakt", {"api_key": KEY, "webhook_secret": "short"}), ("interakt", {"api_key": KEY, "campaigns": [{"template": "t", "campaign_name": "c"}]}),
                           ("aisensy", {"api_key": KEY, "webhook_secret": SECRET}), ("aisensy", {"api_key": KEY, "campaigns": [{"template": "Bad Name", "campaign_name": "c"}]}), ("aisensy", {"api_key": KEY, "campaigns": [{"template": "t", "campaign_name": "bad/name"}]})):
        got = client.put(f"{URL}/{provider}", json=body, headers=auth("a_owner"))
        assert got.status_code == 422 and got.json()["error"]["code"] == "provider_credentials_rejected", (provider, body)
    assert client.put(f"{URL}/interakt", json={"api_key": KEY, "extra": 1}, headers=auth("a_owner")).status_code == 422
    assert store.access(secret_name(TENANT_A.id, "interakt")) is None and store.access(secret_name(TENANT_A.id, "aisensy")) is None


def test_aisensy_keeps_its_campaign_names() -> None:
    client, store = world("aisensy")
    got = client.put(f"{URL}/aisensy", json={"api_key": KEY, "campaigns": [{"template": "visit_confirm", "campaign_name": "Visit Confirm"}]}, headers=auth("a_owner"))
    assert got.status_code == 200
    kept = json.loads(store.access(secret_name(TENANT_A.id, "aisensy")) or "{}")
    assert kept["campaigns"] == [{"template": "visit_confirm", "campaign_name": "Visit Confirm"}]


def test_a_provider_that_is_off_or_not_built_cannot_be_connected() -> None:
    client, store = world("interakt")
    for provider in ("aisensy", "wati", "gupshup", "other"):
        got = client.put(f"{URL}/{provider}", json={"api_key": KEY}, headers=auth("a_owner"))
        assert got.status_code == 409 and got.json()["error"]["code"] == "provider_not_available", provider
    assert client.put(f"{URL}/nobody", json={"api_key": KEY}, headers=auth("a_owner")).status_code == 422


def test_the_checklist_needs_a_connection_and_a_known_step() -> None:
    client, _ = world("interakt")
    assert client.put(f"{URL}/interakt/checklist", json={"id": "webhook_set", "done": True}, headers=auth("a_owner")).json()["error"]["code"] == "provider_not_connected"
    client.put(f"{URL}/interakt", json={"api_key": KEY}, headers=auth("a_owner"))
    got = client.put(f"{URL}/interakt/checklist", json={"id": "webhook_set", "done": True}, headers=auth("a_owner")).json()["provider"]
    assert {c["id"]: c["done"] for c in got["checklist"]} == {"provider_autoreply_off": False, "webhook_set": True}
    assert client.put(f"{URL}/interakt/checklist", json={"id": "nonsense", "done": True}, headers=auth("a_owner")).json()["error"]["code"] == "invalid_checklist_item"


def test_delete_removes_the_key_and_the_test_send_says_why_it_cannot() -> None:
    client, store = world("interakt")
    client.put(f"{URL}/interakt", json={"api_key": KEY}, headers=auth("a_owner"))
    assert client.delete(f"{URL}/interakt", headers=auth("a_owner")).status_code == 200
    assert store.access(secret_name(TENANT_A.id, "interakt")) is None
    assert client.get(URL, headers=auth("a_owner")).json()["providers"][0]["status"] == "not_connected"
    got = client.post(f"{URL}/interakt/test", headers=auth("a_owner"))
    assert got.status_code == 409 and got.json()["error"]["code"] == "test_number_missing"
