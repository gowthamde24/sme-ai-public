"""Job BR: the HTTP side of WhatsApp against in-memory fakes. The public webhook (handshake, signature, size, rate, nothing configured), the role matrix and what reaches the data layer for the
account, templates and conversations, template submission against a fake Graph, and the secrets that must never come back. The database rules are pgTAP 86; the real stack is
tests/integration/test_br_whatsapp.py."""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from app.connector_vault import ConnectorVault
from app.integrations.ratelimit import SlidingWindow
from app.outbox.repository import PostgrestOutboxRepository
from app.suppression.keys import KeyRing, KeyVersion
from app.tenancy.repository import UpstreamError
from app.whatsapp import payloads, routes, webhook
from app.whatsapp.fake_graph import FakeGraph
from app.whatsapp.graph import GraphClient
from app.whatsapp.ingest import WhatsAppIngest
from app.whatsapp.runtime import WhatsAppRuntime
from app.whatsapp.tokens import TokenResolver
from app.workspace_secrets import FakeSecretStore
from tests.catalogue_fakes import FakeStorage
from tests.fakes import TENANT_A, TENANT_B, auth, make_client
from tests.outbox_fakes import FakeOutbox
from tests.test_whatsapp_units import PNI, SECRET, Session
from tests.whatsapp_fakes import FakeWhatsAppRepo

T = f"/v1/tenants/{TENANT_A.id}"
VERIFY = "verify-token-for-tests"
TPL = "55555555-5555-4555-8555-555555555555"
LEAD = "66666666-6666-4666-8666-666666666666"
REF = f"ws_{TENANT_A.id.hex}_shop"   # a token name is a workspace's own: `ws_<workspace id>` and a suffix
ACCOUNT = {"waba_id": "100000000000009", "phone_number_id": PNI, "display_phone": "+91 98765 43210", "coexistence": True, "token_ref": REF}


@pytest.fixture(autouse=True)
def _fresh_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(routes, "PER_ADDRESS", SlidingWindow(1200, 60))
    monkeypatch.setattr(routes, "BAD_PER_ADDRESS", SlidingWindow(20, 60))


class World:
    def __init__(self, *, configured: bool = True, graph: FakeGraph | None = None, app_secrets: dict[str, str] | None = None) -> None:
        self.repo = FakeWhatsAppRepo()
        self.graph = graph or FakeGraph()
        # Meta knows ACCOUNT's number and says it sits on ACCOUNT's account (the typed ids are checked with Meta before they are saved)
        self.graph.phones.setdefault(PNI, {"display_phone_number": "+91 98765 43210", "verified_name": "Shop A"})
        self.graph.waba_phones.setdefault(str(ACCOUNT["waba_id"]), set()).add(PNI)
        ring = KeyRing(KeyVersion(1, b"k" * 32))
        self.secrets = FakeSecretStore()
        self.runtime = WhatsAppRuntime(
            repository=self.repo,
            vault=ConnectorVault(self.secrets),
            ingest=WhatsAppIngest(self.repo, Session(), ring) if configured else None,
            app_secret=SECRET if configured else None,
            verify_token=VERIFY if configured else None,
            app_secrets=app_secrets or {},
            graph=GraphClient("https://graph.example.test", "v25.0", client=httpx.Client(transport=self.graph.transport())),
            tokens=TokenResolver("platform-default-token", {REF: "fake-token"}),   # a shared platform token exists too: a typed name must never reach it
        )
        self.client, _ = make_client(whatsapp=self.runtime)

    def call(self, method: str, path: str, user: str | None, body: Any = None, **claims: Any) -> Any:
        return self.client.request(method, path, json=body, headers=auth(user, **claims) if user else {})

    def post_webhook(self, payload: dict[str, Any], secret: str | None = SECRET, *, sign: bool = True) -> Any:
        body = payloads.raw(payload)
        headers = {"Content-Type": "application/json"}
        if sign:
            headers["X-Hub-Signature-256"] = webhook.sign(body, secret or "")
        return self.client.post("/v1/webhooks/whatsapp", content=body, headers=headers)


@pytest.fixture
def w() -> World:
    return World()


# ------------------------------------------------------------------------------------------------------------------------ the webhook
def test_the_handshake(w: World) -> None:
    ok = w.client.get("/v1/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": VERIFY, "hub.challenge": "1158201444"})
    assert ok.status_code == 200 and ok.text == "1158201444"
    for params in ({"hub.mode": "subscribe", "hub.verify_token": "bad", "hub.challenge": "1"}, {"hub.mode": "subscribe", "hub.challenge": "1"}, {"hub.mode": "subscribe", "hub.verify_token": VERIFY, "hub.challenge": "abc"}):
        assert w.client.get("/v1/webhooks/whatsapp", params=params).status_code == 403
    assert w.repo.calls == []


def test_a_signed_notification_is_stored_and_needs_no_sign_in(w: World) -> None:
    r = w.post_webhook(payloads.inbound(PNI, "919876543210", "wamid.1", text="Hello"))
    assert r.status_code == 200 and r.json() == {"received": 1, "stored": 1, "optouts": 0, "statuses": 0, "duplicates": 0, "ignored": 0}
    assert [c[0] for c in w.repo.calls] == ["ingest_inbound"]


def test_a_stop_message_is_counted_as_an_optout(w: World) -> None:
    assert w.post_webhook(payloads.inbound(PNI, "919876543210", "wamid.2", text="STOP")).json()["optouts"] == 1


def test_a_status_notification(w: World) -> None:
    r = w.post_webhook(payloads.status(PNI, "wamid.S", "delivered", callback=str(uuid.uuid4())))
    assert r.json()["statuses"] == 1 and w.repo.calls[0][0] == "ingest_status"


def test_a_wrong_missing_or_malformed_signature_is_a_401_and_nothing_happens(w: World) -> None:
    payload = payloads.inbound(PNI, "919876543210", "wamid.1")
    assert w.post_webhook(payload, "another-secret").status_code == 401
    assert w.post_webhook(payload, sign=False).status_code == 401
    body = payloads.raw(payload)
    assert w.client.post("/v1/webhooks/whatsapp", content=body, headers={"X-Hub-Signature-256": "sha256=zz"}).status_code == 401
    assert w.client.post("/v1/webhooks/whatsapp", content=body + b" ", headers={"X-Hub-Signature-256": webhook.sign(body, SECRET)}).status_code == 401
    assert w.repo.calls == []


def test_bad_signatures_are_rate_limited_per_address(w: World) -> None:
    payload = payloads.inbound(PNI, "919876543210", "wamid.1")
    codes = [w.post_webhook(payload, "bad").status_code for _ in range(25)]
    assert codes[:20] == [401] * 20 and set(codes[20:]) == {429}
    assert w.post_webhook(payload).status_code in (200, 429), "the limit counts failures; a good one is judged on its own allowance"


def test_junk_from_one_caller_behind_the_proxy_does_not_shut_the_webhook_for_meta(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(routes, "PER_ADDRESS", SlidingWindow(3, 60))
    w.client.app.state.trusted_proxy_hops = 1  # type: ignore[attr-defined]
    body = payloads.raw(payloads.inbound(PNI, "919876543210", "wamid.junk"))
    junk = [w.client.post("/v1/webhooks/whatsapp", content=body, headers={"x-forwarded-for": "198.51.100.66", "X-Hub-Signature-256": "sha256=00"}).status_code for _ in range(5)]
    assert junk == [401, 401, 401, 429, 429]
    good = w.client.post("/v1/webhooks/whatsapp", content=body, headers={"x-forwarded-for": "203.0.113.9", "X-Hub-Signature-256": webhook.sign(body, SECRET)})
    assert good.status_code == 200, "Meta comes from its own address, with its own allowance"


def test_the_body_size_is_capped_before_it_is_read_into_the_database(w: World) -> None:
    big = b"{" + b" " * (webhook.MAX_BODY_BYTES + 10) + b"}"
    r = w.client.post("/v1/webhooks/whatsapp", content=big, headers={"X-Hub-Signature-256": webhook.sign(big, SECRET)})
    assert r.status_code == 413 and w.repo.calls == []


def test_a_signed_body_that_is_not_json_is_a_400(w: World) -> None:
    body = b"not json"
    r = w.client.post("/v1/webhooks/whatsapp", content=body, headers={"X-Hub-Signature-256": webhook.sign(body, SECRET)})
    assert r.status_code == 400


def test_a_data_layer_failure_is_a_5xx_so_meta_retries(w: World) -> None:

    w.repo.fail = UpstreamError("down")
    assert w.post_webhook(payloads.inbound(PNI, "919876543210", "wamid.1")).status_code >= 500


def test_nothing_configured_means_503_not_an_open_door() -> None:
    w = World(configured=False)
    assert w.post_webhook(payloads.inbound(PNI, "919876543210", "wamid.1")).status_code == 503
    assert w.client.get("/v1/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "", "hub.challenge": "1"}).status_code == 503
    bare, _ = make_client()
    assert bare.get("/v1/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.challenge": "1"}).status_code == 503


# ------------------------------------------------------------------------------------------------------------------------ the account
def test_the_account_roles_and_what_is_sent(w: World) -> None:
    assert w.call("GET", T + "/whatsapp/account", "a_admin").json() == {"configured": False, "status": "none"}
    for user in ("a_sales", "a_viewer"):
        assert w.call("GET", T + "/whatsapp/account", user).status_code == 403
    assert w.call("PUT", T + "/whatsapp/account", "a_admin", ACCOUNT).status_code == 403
    assert w.call("PUT", T + "/whatsapp/account", "a_owner", ACCOUNT, aal="aal1").status_code == 403
    assert w.call("PUT", T + "/whatsapp/account", "outsider", ACCOUNT).status_code == 404
    saved = w.call("PUT", T + "/whatsapp/account", "a_owner", ACCOUNT)
    assert saved.status_code == 200 and saved.json()["status"] == "pending" and saved.json()["token_available"] is True and saved.json()["token_ref"] == REF
    assert "token" not in {k for k in saved.json() if k != "token_ref" and k != "token_available"}
    assert w.repo.calls[-1][1]["p_coexistence"] is True
    assert w.call("POST", T + "/whatsapp/account/activate", "a_admin").status_code == 403
    assert w.call("POST", T + "/whatsapp/account/activate", "a_owner").json()["status"] == "active"
    assert w.call("POST", T + "/whatsapp/account/disable", "a_owner").json()["status"] == "disabled"


def test_account_input_is_strict(w: World) -> None:
    for bad in ({**ACCOUNT, "phone_number_id": "abc"}, {**ACCOUNT, "token_ref": "bad ref!"}, {**ACCOUNT, "extra": 1}, {k: v for k, v in ACCOUNT.items() if k != "waba_id"}, {**ACCOUNT, "token": "EAAGsecret"}):
        assert w.call("PUT", T + "/whatsapp/account", "a_owner", bad).status_code == 422, bad


def test_a_token_value_is_never_accepted_or_returned() -> None:
    w = World()
    w.call("PUT", T + "/whatsapp/account", "a_owner", ACCOUNT)
    got = w.call("GET", T + "/whatsapp/account", "a_owner")
    assert "fake-token" not in got.text and "EAAG" not in got.text and got.json()["token_available"] is True


# ------------------------------------------------------------------------------------------------------------------------ templates
TEMPLATE = {"name": "shop_update", "language": "te", "category": "utility", "purpose": "followup", "body": "మీ షాప్ నుండి వార్త: {{1}} ఆపడానికి STOP అని పంపండి."}


def test_template_roles_and_flow(w: World) -> None:
    assert w.call("GET", T + "/whatsapp/templates", "a_sales").status_code == 403
    assert w.call("PUT", T + f"/whatsapp/templates/{TPL}", "a_sales", TEMPLATE).status_code == 403
    saved = w.call("PUT", T + f"/whatsapp/templates/{TPL}", "a_admin", TEMPLATE)
    assert saved.status_code == 200 and saved.json()["template"]["status"] == "draft"
    assert w.call("PUT", T + "/whatsapp/templates/not-a-uuid", "a_admin", TEMPLATE).status_code == 404
    for bad in ({**TEMPLATE, "language": "fr"}, {**TEMPLATE, "purpose": "marketing_blast"}, {**TEMPLATE, "name": "Bad Name"}, {**TEMPLATE, "body": "short"}):
        assert w.call("PUT", T + f"/whatsapp/templates/{TPL}", "a_admin", bad).status_code == 422
    assert w.call("POST", T + f"/whatsapp/templates/{TPL}/status", "a_admin", {"status": "approved"}).json()["template"]["status"] == "approved"
    assert w.call("PUT", T + f"/whatsapp/templates/{TPL}", "a_admin", TEMPLATE).status_code == 409, "an approved template is not edited"
    assert w.call("POST", T + f"/whatsapp/templates/{TPL}/status", "a_admin", {"status": "draft"}).status_code == 422
    assert len(w.call("GET", T + "/whatsapp/templates", "a_owner").json()["templates"]) == 1


def test_a_moved_number_sends_no_template_to_the_account_it_moved_to(w: World) -> None:
    w.call("PUT", T + "/whatsapp/account", "a_owner", ACCOUNT)
    w.call("PUT", T + f"/whatsapp/templates/{TPL}", "a_admin", TEMPLATE)
    assert w.repo.account is not None
    w.repo.account["number_moved"] = True
    r = w.call("POST", T + f"/whatsapp/templates/{TPL}/submit", "a_admin")
    assert r.status_code == 409 and r.json()["error"]["code"] == "whatsapp_not_configured"
    assert w.graph.templates_created == []


def test_a_draft_is_sent_to_meta_for_review_with_the_documented_payload(w: World) -> None:
    w.call("PUT", T + "/whatsapp/account", "a_owner", ACCOUNT)
    w.call("PUT", T + f"/whatsapp/templates/{TPL}", "a_admin", TEMPLATE)
    r = w.call("POST", T + f"/whatsapp/templates/{TPL}/submit", "a_admin")
    assert r.status_code == 200 and r.json()["template"]["status"] == "submitted"
    (created,) = w.graph.templates_created
    assert created["name"] == "shop_update" and created["category"] == "UTILITY" and created["language"] == "te"
    assert created["components"][0]["type"] == "BODY" and "{{1}}" in created["components"][0]["text"]
    assert w.call("POST", T + f"/whatsapp/templates/{TPL}/submit", "a_admin").status_code == 409, "only a draft goes to review"


def test_submitting_without_a_number_or_a_token_is_a_409_and_nothing_goes_to_meta(w: World) -> None:
    w.call("PUT", T + f"/whatsapp/templates/{TPL}", "a_admin", TEMPLATE)
    assert w.call("POST", T + f"/whatsapp/templates/{TPL}/submit", "a_admin").status_code == 409
    w.call("PUT", T + "/whatsapp/account", "a_owner", {**ACCOUNT, "token_ref": "no_such_ref"})
    assert w.call("POST", T + f"/whatsapp/templates/{TPL}/submit", "a_admin").status_code == 409
    assert w.graph.templates_created == []


def test_a_refusal_by_meta_is_a_502_without_its_words(w: World) -> None:
    w.call("PUT", T + "/whatsapp/account", "a_owner", ACCOUNT)
    w.call("PUT", T + f"/whatsapp/templates/{TPL}", "a_admin", TEMPLATE)
    w.graph.tokens = {"other"}
    r = w.call("POST", T + f"/whatsapp/templates/{TPL}/submit", "a_admin")
    assert r.status_code == 502 and r.json()["error"]["code"] == "whatsapp_refused"
    assert w.repo.templates[TPL]["status"] == "draft"


# ------------------------------------------------------------------------------------------------------------------------ conversations
def test_the_inbox_is_for_owner_admin_and_sales(w: World) -> None:
    w.repo.conversations = [{"lead_id": LEAD, "name": "Ravi", "last_at": "2026-10-05T10:00:00+00:00", "unread": True}]
    for user in ("a_owner", "a_admin", "a_sales"):
        r = w.call("GET", T + "/conversations", user)
        assert r.status_code == 200 and r.json()["conversations"][0]["unread"] is True and r.json()["next_before"] is None, user
    assert w.call("GET", T + "/conversations", "a_viewer").status_code == 403
    assert w.call("GET", T + "/conversations", "outsider").status_code == 404
    assert w.call("GET", T + "/conversations?limit=0", "a_owner").status_code == 422


def test_a_full_page_says_where_the_next_begins(w: World) -> None:
    w.repo.conversations = [{"lead_id": LEAD, "last_at": f"2026-10-05T10:0{i}:00+00:00"} for i in range(4)]
    r = w.call("GET", T + "/conversations?limit=3", "a_owner").json()
    assert r["next_before"] == "2026-10-05T10:02:00+00:00"


def test_a_thread_and_marking_it_read(w: World) -> None:
    r = w.call("GET", T + f"/conversations/{LEAD}", "a_sales")
    assert r.status_code == 200 and r.json()["items"][0]["direction"] == "in" and r.json()["window_open"] is True
    assert w.call("GET", T + "/conversations/nope", "a_sales").status_code == 404
    assert w.call("POST", T + f"/conversations/{LEAD}/read", "a_viewer").status_code == 403
    assert w.call("POST", T + f"/conversations/{LEAD}/read", "a_sales").status_code == 204 and w.repo.read == [LEAD]
    assert all(t.count(".") == 2 for t in w.repo.tokens), "every call carried the caller's own token"


def test_the_inbox_and_the_thread_say_whether_automatic_replies_can_go(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    w.repo.conversations = [{"lead_id": LEAD, "last_at": "2026-10-05T10:00:00+00:00"}]
    monkeypatch.setattr(routes, "get_settings", lambda: SimpleNamespace(auto_reply_enabled=False, customer_photos=False))
    assert w.call("GET", T + "/conversations", "a_owner").json()["auto_reply_available"] is False
    assert w.call("GET", T + f"/conversations/{LEAD}", "a_sales").json()["auto_reply_available"] is False
    monkeypatch.setattr(routes, "get_settings", lambda: SimpleNamespace(auto_reply_enabled=True, customer_photos=False))
    assert w.call("GET", T + "/conversations", "a_owner").json()["auto_reply_available"] is True
    assert w.call("GET", T + f"/conversations/{LEAD}", "a_sales").json()["auto_reply_available"] is True
    monkeypatch.setattr(routes, "get_settings", lambda: SimpleNamespace())
    assert w.call("GET", T + "/conversations", "a_owner").json()["auto_reply_available"] is False, "unset means false"


# ------------------------------------------------------------------------------------------------------------------------ "Is this a customer?" and "Not a customer"
REQ = {"request_id": "77777777-7777-4777-8777-777777777777"}


def test_the_number_use_is_set_by_the_owner_or_an_admin(w: World) -> None:
    w.call("PUT", T + "/whatsapp/account", "a_owner", ACCOUNT)
    assert w.call("PUT", T + "/whatsapp/number-use", "a_admin", {"use": "shared"}).json()["number_use"] == "shared"
    assert w.call("PUT", T + "/whatsapp/number-use", "a_sales", {"use": "shared"}).status_code == 403
    assert w.call("PUT", T + "/whatsapp/number-use", "a_owner", {"use": "maybe"}).status_code == 422


def test_yes_a_customer_is_for_every_member_who_chats(w: World) -> None:
    for user in ("a_owner", "a_admin", "a_sales"):
        assert w.call("POST", T + f"/conversations/{LEAD}/customer", user).json() == {"customer_check": "yes"}, user
    assert w.call("POST", T + f"/conversations/{LEAD}/customer", "a_viewer").status_code == 403


def test_not_a_customer_is_the_owners_alone(w: World) -> None:
    assert w.call("GET", T + f"/conversations/{LEAD}/not-a-customer", "a_owner").json()["can_press"] is True
    r = w.call("POST", T + f"/conversations/{LEAD}/not-a-customer", "a_owner", REQ)
    assert r.status_code == 200 and r.json()["removed"] is True
    for user in ("a_admin", "a_sales"):
        assert w.call("POST", T + f"/conversations/{LEAD}/not-a-customer", user, REQ).status_code == 403, user
        assert w.call("GET", T + f"/conversations/{LEAD}/not-a-customer", user).status_code == 403, user
    assert w.call("POST", T + f"/conversations/{LEAD}/not-a-customer", "a_owner", {}).status_code == 422, "a request id is required"
    w.repo.business_records = True
    assert w.call("GET", T + f"/conversations/{LEAD}/not-a-customer", "a_owner").json()["refused"] == "has_business_records"
    r = w.call("POST", T + f"/conversations/{LEAD}/not-a-customer", "a_owner", REQ)
    assert r.status_code == 409 and r.json()["error"]["code"] == "has_business_records"


def test_the_keys_of_every_contact_with_the_number_are_recorded_before_the_press(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    recorded: list[str] = []
    order: list[str] = []
    w.repo.nac_people = [{"id": LEAD, "email": None, "phone": "+0011000003"}, {"id": TPL, "email": "x@example.test", "phone": "+0011000003"}]
    from app.suppression import service as suppression_service

    def record(repo: object, ring: object, token: str, cid: object, email: object, phone: object) -> None:
        recorded.append(str(cid))
        order.append("keys")

    real = w.repo.not_a_customer

    def press(*a: Any, **k: Any) -> dict[str, Any]:
        order.append("press")
        return real(*a, **k)

    monkeypatch.setattr(suppression_service, "record_for_contact", record)
    monkeypatch.setattr(w.repo, "not_a_customer", press)
    assert w.call("POST", T + f"/conversations/{LEAD}/not-a-customer", "a_owner", REQ).status_code == 200
    assert recorded == [LEAD, TPL] and order == ["keys", "keys", "press"]


def test_the_confirm_text_records_the_keys_first_too(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    order: list[str] = []
    w.repo.nac_people = [{"id": LEAD, "email": None, "phone": "+0011000003"}, {"id": TPL, "email": "x@example.test", "phone": None}]
    from app.suppression import service as suppression_service

    real = w.repo.not_a_customer_check

    def check(*a: Any, **k: Any) -> dict[str, Any]:
        order.append("check")
        return real(*a, **k)

    monkeypatch.setattr(suppression_service, "record_for_contact", lambda repo, ring, token, cid, email, phone: order.append(f"{cid} {email} {phone}"))
    monkeypatch.setattr(w.repo, "not_a_customer_check", check)
    assert w.call("GET", T + f"/conversations/{LEAD}/not-a-customer", "a_owner").status_code == 200
    assert order == [f"{LEAD} None +0011000003", f"{TPL} x@example.test None", "check"]


def test_a_key_that_cannot_be_recorded_is_a_409_that_offers_nothing_this_screen_lacks(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.whatsapp.repository import KeyNotRecordedError, PostgrestWhatsAppRepository

    refused = PostgrestWhatsAppRepository._classify(400, {"code": "SM221", "message": "canary-row-data"})
    assert isinstance(refused, KeyNotRecordedError)

    def no_key(*a: object, **k: object) -> None:
        raise refused

    monkeypatch.setattr(w.repo, "not_a_customer", no_key)
    r = w.call("POST", T + f"/conversations/{LEAD}/not-a-customer", "a_owner", REQ)
    assert r.status_code == 409 and r.json()["error"]["code"] == "erasure_key_missing"
    assert "without a key" not in r.text and "canary-row-data" not in r.text


def test_a_sender_without_a_number_cannot_be_ignored_yet(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.whatsapp.repository import NoNumberToIgnoreError

    def no_number(*a: object, **k: object) -> None:
        raise NoNumberToIgnoreError("SM632")

    monkeypatch.setattr(w.repo, "not_a_customer", no_number)
    r = w.call("POST", T + f"/conversations/{LEAD}/not-a-customer", "a_owner", REQ)
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_number_to_ignore"


def test_the_ignored_list_and_undo_are_the_owners(w: World) -> None:
    w.repo.ignored = [{"id": TPL, "last3": "718", "created_at": "2026-12-23T10:00:00+00:00"}]
    assert w.call("GET", T + "/ignored-numbers", "a_owner").json()["ignored_numbers"][0]["last3"] == "718"
    assert w.call("GET", T + "/ignored-numbers", "a_admin").status_code == 403
    assert w.call("DELETE", T + f"/ignored-numbers/{TPL}", "a_admin").status_code == 403
    assert w.call("DELETE", T + f"/ignored-numbers/{TPL}", "a_owner").json() == {"can_send": True}
    assert w.call("DELETE", T + "/ignored-numbers/nope", "a_owner").status_code == 404
    assert w.call("POST", T + f"/ignored-numbers/{TPL}/remove-messages", "a_owner", REQ).status_code in (404, 405), "no separate removal step in v1"


MSG = "77777777-7777-4777-8777-777777777777"
MSG_B = "77777777-7777-4777-8777-77777777777b"
ITEM_A = "88888888-8888-4888-8888-888888888888"
PHOTO_A = "99999999-9999-4999-8999-999999999999"


def _photo_row(tenant: str, message: str, position: int = 1) -> dict[str, Any]:
    return {"tenant_id": tenant, "message_id": message, "position": position, "photo": {"bucket": f"catalogue-{tenant}", "path": f"{ITEM_A}/{PHOTO_A}.jpg", "thumb_path": f"{ITEM_A}/{PHOTO_A}_t.jpg"}}


def _photo_world(w: World) -> tuple[FakeOutbox, FakeStorage, Any]:
    outbox, storage = FakeOutbox(), FakeStorage()
    w.repo.thread_items = [
        {"direction": "out", "id": MSG, "at": "2026-10-05T10:00:00+00:00", "text": "The red one.", "status": "sent", "photos": 1, "channel": "whatsapp"},
        {"direction": "out", "id": MSG_B, "at": "2026-10-05T09:59:00+00:00", "text": "Hello.", "status": "sent", "photos": 0, "channel": "whatsapp"},
        {"direction": "in", "id": "e1", "at": "2026-10-05T09:58:00+00:00", "text": "hello", "channel": "whatsapp"},
    ]
    client, _ = make_client(whatsapp=w.runtime, outbox=outbox, catalogue_storage=storage)
    return outbox, storage, client


def test_a_sent_message_carries_its_catalogue_photos_as_short_lived_links_made_with_the_callers_own_token(w: World) -> None:
    outbox, storage, client = _photo_world(w)
    outbox.media = [_photo_row(str(TENANT_A.id), MSG)]
    for user in ("a_owner", "a_admin", "a_sales"):
        items = client.get(T + f"/conversations/{LEAD}", headers=auth(user)).json()["items"]
        (photo,) = items[0]["media"]
        assert photo["position"] == 1 and f"/object/sign/catalogue-{TENANT_A.id}/{ITEM_A}/{PHOTO_A}_t.jpg?token=" in photo["thumb_url"] and f"{PHOTO_A}.jpg?token=" in photo["url"]
        assert set(photo) == {"position", "thumb_url", "url"} and items[0]["photos"] == 1
        assert "media" not in items[1] and "media" not in items[2]
    assert outbox.calls[-1][2]["message_ids"] == [MSG], "only the messages that have photos are asked for"
    assert {outbox.calls[-1][1]} == {c[1] for c in storage.calls[-1:]}, "read and signed with the same caller's token"
    assert set(storage.expires) == {600}
    before = len(outbox.calls)
    assert client.get(T + f"/conversations/{LEAD}", headers=auth("a_viewer")).status_code == 403
    assert client.get(T + f"/conversations/{LEAD}", headers=auth("outsider")).status_code == 404
    assert len(outbox.calls) == before, "a person who may not read the chat asks for no photo"


def test_the_photos_of_another_business_are_never_in_the_thread(w: World) -> None:
    outbox, storage, client = _photo_world(w)
    outbox.media = [_photo_row(str(TENANT_B.id), MSG)]   # the same message id, in the other business
    items = client.get(T + f"/conversations/{LEAD}", headers=auth("a_owner")).json()["items"]
    assert "media" not in items[0] and items[0]["photos"] == 1 and storage.calls == []
    assert outbox.calls[-1][2]["tenant_id"] == str(TENANT_A.id)


def test_photos_that_cannot_be_read_or_signed_never_break_the_chat(w: World) -> None:
    outbox, storage, client = _photo_world(w)
    outbox.media = [_photo_row(str(TENANT_A.id), MSG)]
    storage.fail_sign = True
    r = client.get(T + f"/conversations/{LEAD}", headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["items"][0]["media"] == [{"position": 1, "thumb_url": None, "url": None}]
    w.repo.thread_items[0].pop("media")   # the fake hands out the same row again
    outbox.raise_next = UpstreamError("down")
    r = client.get(T + f"/conversations/{LEAD}", headers=auth("a_owner"))
    assert r.status_code == 200 and "media" not in r.json()["items"][0] and r.json()["items"][0]["photos"] == 1


def test_the_photos_are_read_with_the_callers_token_inside_one_business() -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=[])

    repo = PostgrestOutboxRepository("https://db.example.test", "anon", client=httpx.Client(base_url="https://db.example.test", transport=httpx.MockTransport(answer)))
    assert repo.message_media("tok", TENANT_A.id, [uuid.UUID(MSG)]) == []
    q = seen[0].url.params
    assert seen[0].url.path == "/outbox_message_media" and q["tenant_id"] == f"eq.{TENANT_A.id}" and q["message_id"] == f"in.({MSG})"
    assert seen[0].headers["Authorization"] == "Bearer tok"
    assert q["outbox_messages.contacts.erased_at"] == "is.null" and "outbox_messages!inner(contacts!inner(" in q["select"], "nothing for an erased customer"
    assert repo.message_media("tok", TENANT_A.id, []) == [] and len(seen) == 1


def test_a_thread_without_photos_asks_for_none(w: World) -> None:
    outbox, storage, client = _photo_world(w)
    w.repo.thread_items = w.repo.thread_items[1:]
    assert client.get(T + f"/conversations/{LEAD}", headers=auth("a_owner")).status_code == 200
    assert outbox.calls == [] and storage.calls == []


def test_the_unwired_feature_is_a_503() -> None:
    bare, _ = make_client()
    assert bare.get(T + "/conversations", headers=auth("a_owner")).status_code == 503
    assert bare.get(T + "/whatsapp/account", headers=auth("a_owner")).status_code == 503
    assert json.loads(bare.get(T + "/whatsapp/account", headers=auth("a_owner")).text)["error"]["code"] == "whatsapp_unavailable"


# ------------------------------------------------------------------------------------------------------------------------ chats: handled_by and the per-chat switch (13 Nov 2026)
def test_the_assistant_switch_and_done_of_a_chat(w: World) -> None:
    for user in ("a_owner", "a_admin", "a_sales"):
        on = w.call("POST", T + f"/conversations/{LEAD}/assistant", user, {"enabled": False})
        assert on.status_code == 200 and on.json() == {"lead_id": LEAD, "assistant_enabled": False}, (user, on.text)
        done = w.call("POST", T + f"/conversations/{LEAD}/done", user, {"done": True})
        assert done.status_code == 200 and done.json() == {"lead_id": LEAD, "done": True}
    assert w.call("POST", T + f"/conversations/{LEAD}/assistant", "a_viewer", {"enabled": True}).status_code == 403
    assert w.call("POST", T + f"/conversations/{LEAD}/done", "a_viewer", {"done": True}).status_code == 403
    assert w.call("POST", T + f"/conversations/{LEAD}/assistant", None, {"enabled": True}).status_code == 401
    assert w.call("POST", T + "/conversations/not-a-uuid/assistant", "a_owner", {"enabled": True}).status_code == 404
    assert w.call("POST", T + f"/conversations/{LEAD}/assistant", "a_owner", {"enabled": "maybe"}).status_code == 422
    assert w.call("POST", T + f"/conversations/{LEAD}/assistant", "a_owner", {"enabled": True, "x": 1}).status_code == 422


# ------------------------------------------------------------------------------------------------------------------ the confirm step (CONFIRM_WITHOUT_AUTHENTICATOR, 21 Nov 2026)
class NoAuthenticator:
    """account_security for a person who never turned the authenticator on."""

    def account_security(self, token: str) -> dict[str, Any]:
        return {"second_factor_on": False, "provider": "google"}


def confirm_world(*, confirm_step: bool) -> World:
    import dataclasses

    w = World()
    w.runtime = dataclasses.replace(w.runtime, confirm_step=confirm_step)
    w.client, _ = make_client(whatsapp=w.runtime, workspace=NoAuthenticator())
    w.call("PUT", T + "/whatsapp/account", "a_owner", ACCOUNT, aal="aal1")
    w.call("PUT", T + f"/whatsapp/templates/{TPL}", "a_admin", TEMPLATE, aal="aal1")
    return w


def test_without_the_authenticator_a_submit_needs_confirm_true_when_the_step_is_on() -> None:
    w = confirm_world(confirm_step=True)
    refused = w.call("POST", T + f"/whatsapp/templates/{TPL}/submit", "a_admin", aal="aal1")
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "confirm_required"
    assert not w.graph.templates_created, "nothing went to Meta"
    assert w.call("POST", T + f"/whatsapp/templates/{TPL}/submit", "a_admin", {"confirm": False}, aal="aal1").status_code == 422
    ok = w.call("POST", T + f"/whatsapp/templates/{TPL}/submit", "a_admin", {"confirm": True}, aal="aal1")
    assert ok.status_code == 200 and ok.json()["template"]["status"] == "submitted"


def test_the_step_is_off_by_default_and_never_asked_of_someone_who_entered_the_code() -> None:
    w = confirm_world(confirm_step=False)
    assert w.call("POST", T + f"/whatsapp/templates/{TPL}/submit", "a_admin", aal="aal1").status_code == 200
    w = confirm_world(confirm_step=True)
    assert w.call("POST", T + f"/whatsapp/templates/{TPL}/submit", "a_admin", aal="aal2").status_code == 200


def test_submit_drafts_has_the_same_step_and_refuses_an_unknown_field() -> None:
    w = confirm_world(confirm_step=True)
    assert w.call("POST", T + "/whatsapp/templates/submit-drafts", "a_admin", aal="aal1").status_code == 422
    assert w.call("POST", T + "/whatsapp/templates/submit-drafts", "a_admin", {"confirm": True, "x": 1}, aal="aal1").status_code == 422
    assert w.call("POST", T + "/whatsapp/templates/submit-drafts", "a_admin", {"confirm": True}, aal="aal1").status_code == 200


# ------------------------------------------------------------------------------------------------------------------------ typed ids are checked with Meta
def test_typed_ids_are_saved_only_when_meta_says_the_number_is_on_that_account() -> None:
    w = World()
    other = {**ACCOUNT, "waba_id": "100000000000777"}   # a real number, but on ANOTHER account
    refused = w.call("PUT", T + "/whatsapp/account", "a_owner", other)
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "whatsapp_no_access"
    unknown = w.call("PUT", T + "/whatsapp/account", "a_owner", {**ACCOUNT, "phone_number_id": "100000000000555"})   # Meta does not know this number
    assert unknown.status_code == 409 and unknown.json()["error"]["code"] == "whatsapp_no_access"
    assert w.repo.calls == []   # nothing was saved on a guess
    saved = w.call("PUT", T + "/whatsapp/account", "a_owner", {**ACCOUNT, "display_phone": "+00 11111 11111"})
    assert saved.status_code == 200
    assert w.repo.calls[-1][1]["p_display_phone"] == "+91 98765 43210"   # Meta's own form of the number, not the typed one


def test_typed_ids_need_a_token_that_exists() -> None:
    w = World()
    no_token = w.call("PUT", T + "/whatsapp/account", "a_owner", {**ACCOUNT, "token_ref": f"ws_{TENANT_A.id.hex}_not_listed"})
    assert no_token.status_code == 409 and no_token.json()["error"]["code"] == "whatsapp_not_configured" and w.repo.calls == []
    wrong = World(graph=FakeGraph({"another-token"}))   # Meta refuses the token the name holds
    assert wrong.call("PUT", T + "/whatsapp/account", "a_owner", ACCOUNT).status_code == 409 and wrong.repo.calls == []


# ------------------------------------------------------------------------------------------------------------------------ a business's own app signs its own webhooks
THEIR_SECRET = "own-app-test-value"


def test_a_business_own_app_secret_vouches_for_its_own_account_only() -> None:
    w = World(app_secrets={"100000000000001": THEIR_SECRET})
    body = payloads.inbound(PNI, "919876543210", "wamid.own1", text="Hello")   # names account 100000000000001
    assert w.post_webhook(body, THEIR_SECRET).status_code == 200   # signed with the business's own app secret
    assert w.post_webhook(body, SECRET).status_code == 200   # ours still works
    assert w.post_webhook(body, "someone-elses-secret").status_code == 401
    # the business's secret cannot vouch for an account that is not listed for it
    stranger = {**body, "entry": [{**body["entry"][0], "id": "100000000000002"}]}
    assert w.post_webhook(stranger, THEIR_SECRET).status_code == 401
    # nor for a body that names its own account AND another one
    mixed = {**body, "entry": [body["entry"][0], {**body["entry"][0], "id": "100000000000002"}]}
    assert w.post_webhook(mixed, THEIR_SECRET).status_code == 401


def test_without_a_listed_secret_a_business_app_signature_is_refused() -> None:
    w = World()
    assert w.post_webhook(payloads.inbound(PNI, "919876543210", "wamid.own2"), THEIR_SECRET).status_code == 401


def test_the_per_account_secrets_setting_is_strict() -> None:
    assert webhook.parse_app_secrets(None) == {} and webhook.parse_app_secrets("") == {}
    assert webhook.parse_app_secrets('{"100000000000001": "s"}') == {"100000000000001": "s"}
    for bad in ("not json", "[]", '{"abc": "s"}', '{"1": ""}', '{"1": 5}'):
        with pytest.raises(ValueError):
            webhook.parse_app_secrets(bad)
    assert webhook.waba_ids(b"{}") is None and webhook.waba_ids(b"not json") is None and webhook.waba_ids(b'{"entry": [{"id": "x"}]}') is None


def test_a_typed_token_name_must_be_this_workspaces_own_and_never_the_shared_token() -> None:
    w = World()
    other_workspace = {**ACCOUNT, "token_ref": f"ws_{uuid.uuid4().hex}_shop"}   # another workspace's name
    refused = w.call("PUT", T + "/whatsapp/account", "a_owner", other_workspace)
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "whatsapp_no_access" and w.repo.calls == []
    for borrowed in ("default", "platform", "shop_a", "ws_"):   # names that would only work through the platform token
        r = w.call("PUT", T + "/whatsapp/account", "a_owner", {**ACCOUNT, "token_ref": borrowed})
        assert r.status_code == 409 and r.json()["error"]["code"] == "whatsapp_no_access", borrowed
    unlisted = {**ACCOUNT, "token_ref": f"ws_{TENANT_A.id.hex}_unlisted"}   # this workspace's prefix, but no such entry: the platform token must not answer for it
    r = w.call("PUT", T + "/whatsapp/account", "a_owner", unlisted)
    assert r.status_code == 409 and r.json()["error"]["code"] == "whatsapp_not_configured" and w.repo.calls == []
