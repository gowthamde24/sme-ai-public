"""WhatsApp coexistence (docs/contracts/whatsapp-coexistence.md): what Meta sends about the shop's phone, and what Connect offers. The database's rules are in supabase/tests/database/370_whatsapp_phone_messages.test.sql."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

from app.suppression.keys import KeyRing, KeyVersion
from app.whatsapp import payloads, webhook
from app.whatsapp.ingest import WhatsAppIngest
from tests.test_whatsapp_routes import World
from tests.test_whatsapp_units import PNI
from tests.whatsapp_fakes import FakeWhatsAppRepo

RING = KeyRing(KeyVersion(1, b"k" * 32))
CUSTOMER = "919876543210"


class Session:
    def token(self) -> str:
        return "channel-token"

    def invalidate(self) -> None: ...


def _change(field: str, value: dict[str, Any], entry_id: str = "100000000000009") -> dict[str, Any]:
    return {"object": "whatsapp_business_account", "entry": [{"id": entry_id, "changes": [{"field": field, "value": value}]}]}


def echo(*messages: dict[str, Any]) -> dict[str, Any]:
    return _change("smb_message_echoes", {"messaging_product": "whatsapp", "metadata": {"phone_number_id": PNI}, "message_echoes": list(messages)})


TEXT = {"from": "15550000000", "to": CUSTOMER, "id": "wamid.echo1", "timestamp": "1760000000", "type": "text", "text": {"body": "Yes, we are open‮"}}
EDIT = {"from": "15550000000", "to": CUSTOMER, "id": "wamid.echo2", "timestamp": "1760000010", "type": "edit", "edit": {"original_message_id": "wamid.echo1", "message": {"type": "text", "text": {"body": "Yes, until 8"}}}}
REVOKE = {"from": "15550000000", "to": CUSTOMER, "id": "wamid.echo3", "timestamp": "1760000020", "type": "revoke", "revoke": {"original_message_id": "wamid.echo1"}}


def handle(payload: dict[str, Any], *, on: bool = True) -> tuple[Any, FakeWhatsAppRepo]:
    repo = FakeWhatsAppRepo()
    return WhatsAppIngest(repo, Session(), RING, coexistence=on).handle(webhook.parse(payload)), repo


def test_a_message_from_the_phone_goes_to_the_database_cleaned_with_the_numbers_key() -> None:
    result, repo = handle(echo(TEXT))
    name, args = repo.calls[-1]
    assert name == "ingest_phone_message" and result.phone == 1
    assert args["p_to"] == CUSTOMER and args["p_text"] == "Yes, we are open" and args["p_kind"] == "text" and args["p_original"] is None
    assert args["p_phone_hmac"] == RING.key_for("phone", "+" + CUSTOMER) and args["p_sent_at"].startswith("2025-10-09T")


def test_an_edit_and_a_take_back_name_the_message_they_change() -> None:
    result, repo = handle(echo(EDIT, REVOKE))
    sent = [a for n, a in repo.calls if n == "ingest_phone_message"]
    assert [(a["p_kind"], a["p_original"], a["p_text"], a["p_phone_hmac"], a["p_to"]) for a in sent] == [("edit", "wamid.echo1", "Yes, until 8", None, None), ("revoke", "wamid.echo1", None, None, None)] and result.phone == 2


def test_a_malformed_or_unplaceable_echo_is_skipped() -> None:
    bad = [{**TEXT, "to": None}, {**TEXT, "id": 5}, {**TEXT, "type": "reaction"}, {**REVOKE, "revoke": {}}, "x"]
    assert webhook.parse(echo(*bad)) == []  # type: ignore[arg-type]


def test_meta_switching_a_number_off_and_on_names_the_shops_account() -> None:
    removed = _change("account_update", {"event": "PARTNER_REMOVED", "waba_info": {"waba_id": "102290129340398", "owner_business_id": "1"}, "disconnection_info": {"reason": "PRIMARY_INACTIVITY"}}, entry_id="999999999999999")
    off = _change("account_update", {"event": "ACCOUNT_OFFBOARDED"}, entry_id="862475293675413")
    other = _change("account_update", {"event": "ACCOUNT_RESTRICTION"})
    assert webhook.parse(removed) == [webhook.AccountEvent("102290129340398", "PARTNER_REMOVED")]
    assert webhook.parse(off) == [webhook.AccountEvent("862475293675413", "ACCOUNT_OFFBOARDED")]
    assert webhook.parse(other) == [] and webhook.parse(_change("account_update", {"event": "PARTNER_REMOVED"})) == []
    result, repo = handle(off)
    assert repo.calls[-1] == ("ingest_account_event", {"p_waba_id": "862475293675413", "p_event": "ACCOUNT_OFFBOARDED"}) and result.phone == 1


def test_with_the_switch_off_nothing_about_the_phone_reaches_the_database() -> None:
    for payload in (echo(TEXT, REVOKE), _change("account_update", {"event": "ACCOUNT_OFFBOARDED"})):
        result, repo = handle(payload, on=False)
        assert repo.calls == [] and result.phone == 0 and result.ignored >= 1
    result, repo = handle(payloads.inbound(PNI, CUSTOMER, "wamid.in"), on=False)
    assert result.stored == 1, "what customers write is handled as before"


def _config(w: World) -> dict[str, Any]:
    return w.call("GET", w_url(w) + "/whatsapp/connect/config", "a_owner").json()  # type: ignore[no-any-return]


def w_url(w: World) -> str:
    from tests.fakes import TENANT_A

    return f"/v1/tenants/{TENANT_A.id}"


def test_connect_offers_the_phone_app_only_when_the_switch_is_on() -> None:
    w = World()
    got = _config(w)
    assert got["onboarding_types"] == ["cloud_api"]
    assert got["launch_extras"] == {"setup": {}, "version": "v5", "features": [{"name": "whatsapp_business_app_onboarding", "enabled": False}]}, "Meta's window does not offer the phone app; the refusal at connect stays as the second guard"
    object.__setattr__(w.runtime, "embedded_version", "v4")
    assert _config(w)["launch_extras"] == {"setup": {}, "sessionInfoVersion": "3"}
    object.__setattr__(w.runtime, "coexistence", True)
    assert _config(w)["onboarding_types"] == ["cloud_api", "coexistence"] and _config(w)["launch_extras"]["featureType"] == "whatsapp_business_app_onboarding"


def test_with_the_switch_off_a_connection_that_keeps_the_phone_app_is_refused_before_meta_is_asked() -> None:
    w = World()
    for name, value in (("app_id", "1407102551140162"), ("config_id", "999000111222"), ("app_secret", "s"), ("tokens", type(w.runtime.tokens)("platform-token", {}))):
        object.__setattr__(w.runtime, name, value)
    body = {"waba_id": "100000000000009", "phone_number_id": PNI, "code": "abcdefghij0123456789"}
    for extra in ({"coexistence": True}, {"is_on_biz_app": True}):
        got = w.call("POST", w_url(w) + "/whatsapp/connect", "a_owner", {**body, **extra})
        assert got.status_code == 409 and got.json()["error"]["code"] == "whatsapp_coexistence_off"
    assert w.repo.account is None


def test_a_businesss_own_app_speaks_only_for_its_own_account() -> None:
    mine, theirs = "100000000000009", "555555555555555"
    removal = _change("account_update", {"event": "PARTNER_REMOVED", "waba_info": {"waba_id": theirs}}, entry_id=mine)
    own = _change("account_update", {"event": "ACCOUNT_OFFBOARDED"}, entry_id=mine)
    assert webhook.bound_to_signer(webhook.parse(removal)) == [] and len(webhook.bound_to_signer(webhook.parse(own))) == 1
    repo = FakeWhatsAppRepo()
    WhatsAppIngest(repo, Session(), RING, coexistence=True).handle(webhook.bound_to_signer(webhook.parse(echo(TEXT))))
    assert repo.calls[-1][1]["p_waba_id"] == mine, "the database accepts the echo only for a number of that account"
    result, repo = handle(echo(TEXT))
    assert "p_waba_id" not in repo.calls[-1][1], "our own app's signature covers every account"


def test_the_webhook_ties_a_businesss_own_signature_to_its_account() -> None:
    w = World(app_secrets={"100000000000009": "their-own-secret"})
    object.__setattr__(w.runtime.ingest, "_coexistence", True)
    bad = _change("account_update", {"event": "PARTNER_REMOVED", "waba_info": {"waba_id": "555555555555555"}}, entry_id="100000000000009")
    assert w.post_webhook(bad, secret="their-own-secret").status_code == 200 and not [c for c in w.repo.calls if c[0] == "ingest_account_event"]
    assert w.post_webhook(bad).status_code == 200 and [c for c in w.repo.calls if c[0] == "ingest_account_event"], "signed by our app: accepted"
