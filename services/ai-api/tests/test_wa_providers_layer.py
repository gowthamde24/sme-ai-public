"""The WhatsApp provider layer (docs/contracts/wa-providers.md): one interface, Meta's Cloud API and 360dialog behind it, a registry that picks by the connection's provider, and a per-connection inbound address whose
workspace is the CONNECTION's. Contract tests run against every adapter (a fake provider among them); then the refusals (another account, a wrong secret, a switch that is off) and the connect, state and disconnect
steps. No network: a mock transport answers for 360dialog, the in-process fake Graph for Meta."""

# ruff: noqa: E501

from __future__ import annotations

import base64
import json
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import httpx
import pytest

from app.connector_vault import ConnectorVault, secret_name
from app.integrations.ratelimit import SlidingWindow
from app.outbound_http import GuardedHttp
from app.outbox.adapter import SendResult
from app.suppression.keys import KeyRing, KeyVersion
from app.whatsapp import payloads, routes, webhook
from app.whatsapp.channel import (
    Access,
    Connection,
    Identity,
    TemplateInfo,
    WaChannel,
    WebhookRefused,
)
from app.whatsapp.connections import ConnectionService
from app.whatsapp.dialog360 import KEY_KIND, Dialog360Adapter, basic_header, hash_secret, new_secret
from app.whatsapp.fake_graph import FakeGraph
from app.whatsapp.graph import GraphClient
from app.whatsapp.ingest import WhatsAppIngest
from app.whatsapp.meta_channel import MetaCloudAdapter
from app.whatsapp.registry import ProviderOff, ProviderRegistry, build_registry
from app.whatsapp.runtime import WhatsAppRuntime
from app.workspace_secrets import FakeSecretStore
from tests.fakes import TENANT_A, TENANT_B, auth, make_client
from tests.test_whatsapp_units import Session
from tests.whatsapp_fakes import FakeWhatsAppRepo

WABA = "100000000000001"   # the account id payloads.inbound writes into `entry[].id`
NUM = "200000000000002"
OTHER_WABA = "100000000000099"
OTHER_NUM = "200000000000099"
TO = "919876543210"
KEY = "k-360-abcdefgh"
APP = "meta-app-sec"
PUBLIC = lambda host, port: ["93.184.216.34"]  # noqa: E731 - a public address; nothing is sent: a mock transport answers
CID = uuid.UUID("11111111-1111-4111-8111-111111111111")
CID_B = uuid.UUID("22222222-2222-4222-8222-222222222222")
BASE = "https://api.example.test"


@pytest.fixture(autouse=True)
def _fresh_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(routes, "PER_ADDRESS", SlidingWindow(1200, 60))
    monkeypatch.setattr(routes, "BAD_PER_ADDRESS", SlidingWindow(20, 60))
    monkeypatch.setattr(routes, "PER_CONNECTION", SlidingWindow(1200, 60))


# ------------------------------------------------------------------------------------------------------------------------ a fake provider and the two real ones, behind the same harness
class FakeProvider:
    """A provider that is not Meta and not 360dialog: it exists to show that nothing in the layer depends on a provider's name."""

    provider = "fake"

    def identity(self) -> Identity:
        return Identity("fake", WABA, NUM, None)

    def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> list[webhook.Event]:
        if headers.get("x-fake") != "ok":
            raise WebhookRefused("bad_secret")
        try:
            payload = json.loads(body)
        except ValueError:
            raise WebhookRefused("bad_body") from None
        return self.parse(payload)

    def parse(self, payload: Any) -> list[webhook.Event]:
        return webhook.parse(payload)

    def send_text(self, to: str, text: str, *, callback: str | None = None) -> SendResult:
        return SendResult(True, "fake.1")

    def send_template(self, to: str, name: str, language: str, variables: list[str], *, callback: str | None = None, opt_out: bool = False) -> SendResult:
        return SendResult(True, "fake.2")

    def list_templates(self) -> list[TemplateInfo] | None:
        return [TemplateInfo("visit", "en", "APPROVED")]

    def check_access(self) -> Access:
        return Access(True, None, WABA)


@dataclass
class Harness:
    name: str
    adapter: WaChannel
    good: Callable[[bytes], dict[str, str]]   # the headers a genuine sender would send with this body
    bad: Callable[[bytes], dict[str, str]]    # headers that must be refused
    bare: WaChannel   # the same provider with NO credentials (nothing to send with)


def meta_harness() -> Harness:
    graph = FakeGraph()
    graph.phones[NUM] = {"display_phone_number": "+91 98765 43210", "verified_name": "Shop"}
    graph.waba_phones[WABA] = {NUM}
    graph.inbound_from(TO)
    graph.approve_template("visit", "en")
    graph.templates_created.append({"name": "visit", "language": "en"})
    client = GraphClient("https://graph.example.test", "v25.0", client=httpx.Client(transport=graph.transport()))
    adapter = MetaCloudAdapter(app_secret=APP, graph=client, token="fake-token", waba_id=WABA, phone_number_id=NUM)  # noqa: S106
    return Harness("meta", adapter, lambda b: {"X-Hub-Signature-256": webhook.sign(b, APP)}, lambda b: {"X-Hub-Signature-256": webhook.sign(b, "wrong")}, MetaCloudAdapter(app_secret=APP))


def d360_handler(seen: list[httpx.Request] | None = None, *, status: int = 200) -> Callable[[httpx.Request], httpx.Response]:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        if request.headers.get("d360-api-key") != KEY:
            return httpx.Response(401, json={"error": "unauthorized"})
        if status != 200:
            return httpx.Response(status, json={})
        path = request.url.path
        if request.method == "POST" and path == "/messages":
            return httpx.Response(200, json={"messaging_product": "whatsapp", "contacts": [{"input": TO, "wa_id": TO}], "messages": [{"id": "wamid.360"}]})
        if request.method == "GET" and path == "/message_templates":
            return httpx.Response(200, json={"data": [{"name": "visit", "language": "en", "status": "APPROVED"}, {"name": "x", "language": "en"}], "paging": {}})
        if request.method == "GET" and path == "/waba_webhook":
            return httpx.Response(200, json={"waba_id": int(WABA), "numbers_on_this_waba": [NUM], "url": "", "headers": {}})
        if request.method == "POST" and path == "/v1/configs/webhook":
            return httpx.Response(201, json={"message": "Webhook update has been started"})
        return httpx.Response(404, json={})

    return handler


def conn(connection_id: uuid.UUID = CID, tenant: uuid.UUID = TENANT_A.id, secret: str = "sec-a", waba: str = WABA, number: str = NUM) -> Connection:  # noqa: S107
    return Connection(connection_id, tenant, "360dialog", waba, number, "+91 98765 43210", hash_secret(secret))


def d360(handler: Callable[[httpx.Request], httpx.Response] | None = None, connection: Connection | None = None, key: str | None = KEY) -> Dialog360Adapter:
    http = GuardedHttp(resolver=PUBLIC, transport=httpx.MockTransport(handler or d360_handler()))
    return Dialog360Adapter(connection or conn(), api_key=(lambda: key) if key else None, http=http)


def d360_harness() -> Harness:
    return Harness("360dialog", d360(), lambda b: {"Authorization": basic_header(CID, "sec-a")}, lambda b: {"Authorization": basic_header(CID, "sec-wrong")}, d360(key=None))


def fake_harness() -> Harness:
    return Harness("fake", FakeProvider(), lambda b: {"x-fake": "ok"}, lambda b: {"x-fake": "no"}, FakeProvider())


HARNESSES = [meta_harness, d360_harness, fake_harness]


def inbound_body(number: str = NUM, waba: str = WABA, wamid: str = "wamid.A") -> bytes:
    payload = payloads.inbound(number, TO, wamid, text="Hello")
    payload["entry"][0]["id"] = waba
    return payloads.raw(payload)


# ------------------------------------------------------------------------------------------------------------------------ the contract, for every provider
@pytest.fixture(params=HARNESSES, ids=lambda f: f.__name__.removesuffix("_harness"))
def h(request: pytest.FixtureRequest) -> Harness:
    return request.param()  # type: ignore[no-any-return]


def test_every_provider_has_the_whole_interface(h: Harness) -> None:
    for name in ("identity", "verify_webhook", "parse", "send_text", "send_template", "list_templates", "check_access"):
        assert callable(getattr(h.adapter, name)), name
    assert h.adapter.provider == h.name
    ident = h.adapter.identity()
    assert (ident.provider, ident.account_ref, ident.number_ref) == (h.name, WABA, NUM)


def test_a_genuine_body_becomes_the_internal_events(h: Harness) -> None:
    body = inbound_body()
    events = h.adapter.verify_webhook(h.good(body), body)
    (event,) = events
    assert isinstance(event, webhook.Inbound) and (event.phone_number_id, event.wamid, event.sender, event.text) == (NUM, "wamid.A", TO, "Hello")
    status = payloads.raw(payloads.status(NUM, "wamid.S", "delivered"))
    (st,) = h.adapter.verify_webhook(h.good(status), status)
    assert isinstance(st, webhook.Status) and st.status == "delivered"


def test_a_body_from_anyone_else_is_refused_and_nothing_is_read(h: Harness) -> None:
    body = inbound_body()
    with pytest.raises(WebhookRefused) as refused:
        h.adapter.verify_webhook(h.bad(body), body)
    assert refused.value.reason in ("bad_signature", "bad_secret")
    with pytest.raises(WebhookRefused):
        h.adapter.verify_webhook({}, body)
    with pytest.raises(WebhookRefused) as junk:
        h.adapter.verify_webhook(h.good(b"not json"), b"not json")
    assert junk.value.reason == "bad_body"


def test_sending_a_text_and_a_template(h: Harness) -> None:
    text = h.adapter.send_text("+" + TO, "Your saree is ready.")
    assert text.ok and text.adapter_message_id
    tpl = h.adapter.send_template("+" + TO, "visit", "en", ["Ravi"])
    assert tpl.ok and tpl.adapter_message_id


def test_templates_and_access(h: Harness) -> None:
    templates = h.adapter.list_templates()
    assert templates is not None and [(t.name, t.language, t.status.upper()) for t in templates] == [("visit", "en", "APPROVED")]
    assert h.adapter.check_access().ok


def test_without_credentials_nothing_is_sent_and_nothing_is_claimed(h: Harness) -> None:
    if h.name == "fake":
        pytest.skip("the fake provider has no credential")
    assert h.bare.send_text("+" + TO, "x") == SendResult(False, None, "not_configured")
    assert h.bare.send_template("+" + TO, "visit", "en", []) == SendResult(False, None, "not_configured")
    assert h.bare.list_templates() is None
    assert h.bare.check_access() == Access(False, "not_configured")


def test_an_adapter_never_shows_its_secrets_in_a_repr(h: Harness) -> None:
    for secret in (KEY, APP, "sec-a"):
        assert secret not in repr(h.adapter)
    assert "sec-a" not in repr(conn())


# ------------------------------------------------------------------------------------------------------------------------ 360dialog specifics
def test_360dialog_sends_in_metas_format_with_its_own_key_header_and_no_plus() -> None:
    seen: list[httpx.Request] = []
    a = d360(d360_handler(seen))
    assert a.send_text("+" + TO, "Hi there").adapter_message_id == "wamid.360"
    a.send_template("+" + TO, "visit", "en", ["Ravi"], opt_out=True)
    first, second = seen
    assert (first.headers["host"], first.url.path, first.headers["d360-api-key"]) == ("waba-v2.360dialog.io", "/messages", KEY)
    body = json.loads(first.content)
    assert body["messaging_product"] == "whatsapp" and body["to"] == TO and body["type"] == "text" and body["text"]["body"] == "Hi there"
    assert "biz_opaque_callback_data" not in body, "not verified to be accepted by 360dialog: not sent"
    tpl = json.loads(second.content)
    assert tpl["type"] == "template" and tpl["template"]["name"] == "visit" and tpl["template"]["components"][0]["parameters"][0]["text"] == "Ravi" and "biz_opaque_callback_data" not in tpl


@pytest.mark.parametrize(
    ("status", "expected"),
    [(401, ("not_configured", False)), (403, ("not_configured", False)), (429, ("rate_limited", True)), (500, ("adapter_error", True)), (503, ("adapter_error", True)), (400, ("rejected", False)), (422, ("rejected", False))],
)
def test_360dialog_refusals_are_closed_words(status: int, expected: tuple[str, bool]) -> None:
    got = d360(lambda r: httpx.Response(status, json={"error": "some provider text"})).send_text(TO, "x")
    assert (got.failure_code, got.retry) == expected and not got.ok
    assert "provider text" not in repr(got)


def test_an_answer_without_a_message_id_is_not_a_success() -> None:
    got = d360(lambda r: httpx.Response(200, json={"ok": True})).send_text(TO, "x")
    assert (got.ok, got.failure_code, got.retry) == (False, "adapter_error", False), "never counted as sent, never retried into a double send"


def test_the_network_failing_is_retryable() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("t")

    got = d360(boom).send_text(TO, "x")
    assert (got.ok, got.failure_code, got.retry) == (False, "timeout", True)


def test_360dialog_access_reads_the_account_the_key_belongs_to() -> None:
    assert d360().check_access() == Access(True, None, WABA, (NUM,))
    assert d360(key="k-wrong-123456").check_access() == Access(False, "credentials_rejected")
    assert d360(lambda r: httpx.Response(429, json={})).check_access().reason == "rate_limited"
    assert d360(lambda r: httpx.Response(500, json={})).check_access().reason == "unavailable"


def test_the_vendor_address_is_pinned_and_private_names_are_refused() -> None:
    private = GuardedHttp(resolver=lambda h, p: ["10.0.0.5"], transport=httpx.MockTransport(d360_handler()))
    got = Dialog360Adapter(conn(), api_key=lambda: KEY, http=private).send_text(TO, "x")
    assert not got.ok and got.failure_code in ("not_configured", "adapter_error", "rejected")


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": ""}, {"Authorization": "Bearer abc"}, {"Authorization": "Basic !!!notbase64"}, {"Authorization": "Basic " + base64.b64encode(b"nocolon").decode()},
     {"Authorization": basic_header(CID, "sec-wrong")}, {"Authorization": basic_header(CID_B, "sec-a")}, {"Authorization": basic_header(CID, "")}],
)
def test_360dialog_senders_must_present_the_connection_id_and_its_secret(headers: dict[str, str]) -> None:
    body = inbound_body()
    with pytest.raises(WebhookRefused) as refused:
        d360().verify_webhook(headers, body)
    assert refused.value.reason == "bad_secret"


def test_a_connection_without_a_stored_hash_accepts_nobody() -> None:
    body = inbound_body()
    a = Dialog360Adapter(Connection(CID, TENANT_A.id, "360dialog", WABA, NUM), api_key=None, http=None)
    with pytest.raises(WebhookRefused):
        a.verify_webhook({"Authorization": basic_header(CID, "")}, body)


@pytest.mark.parametrize(
    "body",
    [inbound_body(number=OTHER_NUM), inbound_body(waba=OTHER_WABA), inbound_body(number=OTHER_NUM, waba=OTHER_WABA)],
    ids=["other-number", "other-account", "both"],
)
def test_a_body_that_names_another_account_is_refused_even_with_the_right_secret(body: bytes) -> None:
    with pytest.raises(WebhookRefused) as refused:
        d360().verify_webhook({"Authorization": basic_header(CID, "sec-a")}, body)
    assert refused.value.reason == "wrong_account"


def test_one_foreign_entry_among_ours_refuses_the_whole_body() -> None:
    ours = json.loads(inbound_body(wamid="wamid.1"))
    theirs = json.loads(inbound_body(number=OTHER_NUM, waba=OTHER_WABA, wamid="wamid.2"))
    mixed = payloads.raw({**ours, "entry": ours["entry"] + theirs["entry"]})
    with pytest.raises(WebhookRefused) as refused:
        d360().verify_webhook({"Authorization": basic_header(CID, "sec-a")}, mixed)
    assert refused.value.reason == "wrong_account"
    inside = json.loads(inbound_body())
    inside["entry"][0]["changes"].append(json.loads(inbound_body(number=OTHER_NUM))["entry"][0]["changes"][0])
    with pytest.raises(WebhookRefused):
        d360().verify_webhook({"Authorization": basic_header(CID, "sec-a")}, payloads.raw(inside))


def test_a_change_that_carries_messages_without_naming_its_number_is_refused() -> None:
    payload = json.loads(inbound_body())
    del payload["entry"][0]["changes"][0]["value"]["metadata"]
    with pytest.raises(WebhookRefused) as refused:
        d360().verify_webhook({"Authorization": basic_header(CID, "sec-a")}, payloads.raw(payload))
    assert refused.value.reason == "wrong_account"
    for odd in (b"[]", b"{}", b'{"object":"page","entry":[{}]}', b'{"object":"whatsapp_business_account","entry":[]}', b'{"object":"whatsapp_business_account","entry":["x"]}'):
        with pytest.raises(WebhookRefused):
            d360().verify_webhook({"Authorization": basic_header(CID, "sec-a")}, odd)


def test_a_group_message_is_not_an_enquiry() -> None:
    payload = json.loads(inbound_body())
    value = payload["entry"][0]["changes"][0]["value"]
    value["messages"].append({"from": TO, "id": "wamid.G", "timestamp": "1760000000", "type": "text", "text": {"body": "in a group"}, "group_id": "grp"})
    got = d360().verify_webhook({"Authorization": basic_header(CID, "sec-a")}, payloads.raw(payload))
    assert [e.wamid for e in got if isinstance(e, webhook.Inbound)] == ["wamid.A"]


def test_the_oversized_body_is_refused_before_it_is_read() -> None:
    with pytest.raises(WebhookRefused) as refused:
        d360().verify_webhook({"Authorization": basic_header(CID, "sec-a")}, b" " * (webhook.MAX_BODY_BYTES + 1))
    assert refused.value.reason == "too_large"


def test_templates_are_listed_across_pages_and_a_failure_keeps_none() -> None:
    pages = iter([{"data": [{"name": "a", "language": "en", "status": "APPROVED"}], "paging": {"next": "https://waba-v2.360dialog.io/message_templates?after=x"}}, {"data": [{"name": "b", "language": "te", "status": "REJECTED", "rejected_reason": "BAD"}]}])
    got = d360(lambda r: httpx.Response(200, json=next(pages))).list_templates()
    assert got == [TemplateInfo("a", "en", "APPROVED"), TemplateInfo("b", "te", "REJECTED", "BAD")]
    assert d360(lambda r: httpx.Response(500, json={})).list_templates() is None


# ------------------------------------------------------------------------------------------------------------------------ the registry
def test_the_registry_picks_the_adapter_by_the_connections_provider() -> None:
    registry = build_registry(frozenset({"360dialog"}), http=GuardedHttp(resolver=PUBLIC, transport=httpx.MockTransport(d360_handler())), meta=lambda c: MetaCloudAdapter(waba_id=c.waba_id, phone_number_id=c.phone_number_id))
    assert registry.providers() == ("360dialog", "meta")
    a = registry.for_connection(conn())
    assert isinstance(a, Dialog360Adapter) and a.identity().number_ref == NUM
    m = registry.for_connection(Connection(CID, TENANT_A.id, "meta", WABA, NUM))
    assert isinstance(m, MetaCloudAdapter)


def test_a_provider_whose_switch_is_off_or_unknown_is_never_replaced_by_another() -> None:
    off = build_registry(frozenset())
    assert off.providers() == () and not off.has("360dialog")
    with pytest.raises(ProviderOff):
        off.for_connection(conn())
    fake = ProviderRegistry({"fake": lambda c: FakeProvider()})
    with pytest.raises(ProviderOff):
        fake.for_connection(conn())
    assert isinstance(fake.for_connection(Connection(CID, TENANT_A.id, "fake", WABA, NUM)), FakeProvider)


def test_the_360dialog_key_comes_from_the_workspace_prefixed_secret_of_its_own_workspace() -> None:
    store = FakeSecretStore()
    vault = ConnectorVault(store)
    vault.put(TENANT_A.id, KEY_KIND, {"api_key": KEY})
    vault.put(TENANT_B.id, KEY_KIND, {"api_key": "k-other-12345678"})
    seen: list[httpx.Request] = []
    registry = build_registry(frozenset({"360dialog"}), vault=vault, http=GuardedHttp(resolver=PUBLIC, transport=httpx.MockTransport(d360_handler(seen))))
    assert registry.for_connection(conn(tenant=TENANT_A.id)).send_text(TO, "x").ok
    assert seen[0].headers["d360-api-key"] == KEY
    assert not registry.for_connection(conn(tenant=TENANT_B.id)).send_text(TO, "x").ok, "another workspace's key is another key"
    assert secret_name(TENANT_A.id, KEY_KIND) == f"sme-ws-{TENANT_A.id}-conn-wa-360dialog"
    assert not registry.for_connection(conn(tenant=uuid.uuid4())).send_text(TO, "x").ok, "no key stored for that workspace: nothing sent"


# ------------------------------------------------------------------------------------------------------------------------ the inbound address, over HTTP
class World:
    def __init__(self, *, flag: bool = True, switch: bool = True, handler: Callable[[httpx.Request], httpx.Response] | None = None, public: str | None = BASE) -> None:
        self.repo = FakeWhatsAppRepo()
        self.store = FakeSecretStore()
        self.vault = ConnectorVault(self.store)
        self.seen: list[httpx.Request] = []
        http = GuardedHttp(resolver=PUBLIC, transport=httpx.MockTransport(handler or d360_handler(self.seen)))
        registry = build_registry(frozenset({"360dialog"}) if switch else frozenset(), vault=self.vault, http=http)
        self.session = Session()
        ring = KeyRing(KeyVersion(1, b"k" * 32))
        service = ConnectionService(self.repo, self.session, registry, vault=self.vault, public_base_url=public, http=http) if flag else None
        self.runtime = WhatsAppRuntime(repository=self.repo, ingest=WhatsAppIngest(self.repo, self.session, ring), app_secret=APP, connections=service)
        self.client, _ = make_client(whatsapp=self.runtime)
        for cid, tenant, secret, number, waba in ((CID, TENANT_A.id, "sec-a", NUM, WABA), (CID_B, TENANT_B.id, "sec-b", OTHER_NUM, OTHER_WABA)):
            self.repo.connections[cid] = {"tenant_id": str(tenant), "provider": "360dialog", "waba_id": waba, "phone_number_id": number, "display_phone": None, "secret_hash": hash_secret(secret)}

    def post(self, connection_id: uuid.UUID | str, body: bytes, headers: dict[str, str] | None = None) -> Any:
        return self.client.post(f"/v1/webhooks/wa/{connection_id}", content=body, headers={"Content-Type": "application/json", **(headers or {})})

    def ingested(self) -> list[Any]:
        return [args for name, args in self.repo.calls if name in ("ingest_inbound", "ingest_status")]


def good(connection_id: uuid.UUID = CID, secret: str = "sec-a") -> dict[str, str]:  # noqa: S107
    return {"Authorization": basic_header(connection_id, secret)}


def test_while_the_flag_is_off_the_address_does_not_exist() -> None:
    w = World(flag=False)
    r = w.post(CID, inbound_body(), good())
    assert r.status_code == 404 and w.repo.calls == []
    assert w.client.get(f"/v1/tenants/{TENANT_A.id}/wa-connections", headers=auth("a_owner")).status_code == 404
    assert w.client.put(f"/v1/tenants/{TENANT_A.id}/wa-connections/360dialog", json={"api_key": KEY, "waba_id": WABA, "phone_number_id": NUM}, headers=auth("a_owner")).status_code == 404
    assert w.client.post(f"/v1/tenants/{TENANT_A.id}/wa-connections/360dialog/disconnect", headers=auth("a_owner")).status_code == 404


def test_a_genuine_post_is_filed_under_the_connections_number() -> None:
    w = World()
    r = w.post(CID, inbound_body(), good())
    assert r.status_code == 200 and r.json()["stored"] == 1
    (args,) = w.ingested()
    assert args["p_phone_number_id"] == NUM and args["p_wamid"] == "wamid.A"
    assert [c[0] for c in w.repo.calls] == ["connection_for", "ingest_inbound"]
    assert w.repo.tokens[0] == "channel-token", "the connection is found with the channel account's own token"


def test_delivery_statuses_are_handled_too() -> None:
    w = World()
    r = w.post(CID, payloads.raw(payloads.status(NUM, "wamid.S", "delivered")), good())
    assert r.status_code == 200 and r.json()["statuses"] == 1


def test_an_unknown_malformed_or_switched_off_address_is_404_and_stores_nothing() -> None:
    w = World()
    for cid in (uuid.uuid4(), "not-a-uuid", "1", uuid.UUID(int=0)):
        assert w.post(cid, inbound_body(), good()).status_code == 404, cid
    assert w.ingested() == []
    off = World(switch=False)
    assert off.post(CID, inbound_body(), good()).status_code == 404 and off.ingested() == []


def test_a_wrong_or_missing_secret_is_401_and_nothing_is_stored() -> None:
    w = World()
    for headers in ({}, good(secret="sec-wrong"), good(CID_B, "sec-a"), {"X-Hub-Signature-256": webhook.sign(inbound_body(), APP)}):
        assert w.post(CID, inbound_body(), headers).status_code == 401, headers
    assert w.ingested() == []


def test_one_workspaces_secret_cannot_post_into_another_workspace() -> None:
    w = World()
    a_body, b_body = inbound_body(), inbound_body(number=OTHER_NUM, waba=OTHER_WABA, wamid="wamid.B")
    # B's own credentials and B's body at A's address
    assert w.post(CID, b_body, good(CID_B, "sec-b")).status_code == 401
    assert w.post(CID, b_body, good(CID, "sec-b")).status_code == 401
    # A holds the right secret but names B's number and account: refused (the payload's account is only cross-checked)
    assert w.post(CID, b_body, good(CID, "sec-a")).status_code == 403
    assert w.post(CID_B, a_body, good(CID_B, "sec-b")).status_code == 403
    assert w.post(CID, inbound_body(number=OTHER_NUM), good(CID, "sec-a")).status_code == 403
    assert w.post(CID, inbound_body(waba=OTHER_WABA), good(CID, "sec-a")).status_code == 403
    assert w.ingested() == []
    # and each one's own still works, filed under its own number
    assert w.post(CID, a_body, good(CID, "sec-a")).status_code == 200
    assert w.post(CID_B, b_body, good(CID_B, "sec-b")).status_code == 200
    assert [a["p_phone_number_id"] for a in w.ingested()] == [NUM, OTHER_NUM]


def test_metas_signature_is_not_a_key_to_a_connection_and_the_connection_secret_is_not_metas() -> None:
    w = World()
    body = inbound_body()
    assert w.post(CID, body, {"X-Hub-Signature-256": webhook.sign(body, APP)}).status_code == 401
    assert w.client.post("/v1/webhooks/whatsapp", content=body, headers=good()).status_code == 401
    assert w.ingested() == []


def test_oversized_bodies_and_the_junk_limit() -> None:
    w = World()
    assert w.post(CID, b" " * (webhook.MAX_BODY_BYTES + 1), good()).status_code == 413
    codes = [w.post(CID, inbound_body(), good(secret="sec-wrong")).status_code for _ in range(25)]
    assert codes[:20] == [401] * 20 and set(codes[20:]) == {429}


def test_a_big_batch_is_taken_without_a_sign_in_up_to_metas_own_limit() -> None:
    w = World()
    padded = inbound_body() + b" " * 200_000   # more than the 64 KB an unknown caller may normally send
    assert w.post(CID, padded, good()).status_code == 200


def test_a_malformed_body_with_the_right_secret_is_400() -> None:
    w = World()
    assert w.post(CID, b"not json", good()).status_code == 400
    assert w.ingested() == []


def test_the_existing_meta_route_still_answers_as_before() -> None:
    w = World()
    body = payloads.raw(payloads.inbound(NUM, TO, "wamid.M"))
    ok = w.client.post("/v1/webhooks/whatsapp", content=body, headers={"X-Hub-Signature-256": webhook.sign(body, APP)})
    assert ok.status_code == 200 and ok.json()["stored"] == 1
    assert w.client.post("/v1/webhooks/whatsapp", content=body, headers={"X-Hub-Signature-256": webhook.sign(body, "bad")}).status_code == 401
    assert w.client.post("/v1/webhooks/whatsapp", content=b"{", headers={"X-Hub-Signature-256": webhook.sign(b"{", APP)}).status_code == 400


# ------------------------------------------------------------------------------------------------------------------------ connect, state, disconnect
T = f"/v1/tenants/{TENANT_A.id}/wa-connections"
CONNECT = {"api_key": KEY, "waba_id": WABA, "phone_number_id": NUM, "display_phone": "+91 98765 43210", "coexistence": True}


def test_connect_checks_the_key_binds_the_connection_keeps_the_key_and_registers_the_webhook() -> None:
    w = World()
    r = w.client.put(f"{T}/360dialog", json=CONNECT, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    got = r.json()
    assert (got["provider"], got["status"], got["webhook_registered"], got["waba_id"], got["phone_number_id"]) == ("360dialog", "pending", True, WABA, NUM)
    assert KEY not in r.text and "k-360" not in r.text
    # the key is in the workspace secrets store, under this workspace's prefix, and nowhere else
    assert json.loads(w.store.access(secret_name(TENANT_A.id, KEY_KIND)) or "{}")["api_key"] == KEY
    assert list(w.store.secrets) == [f"sme-ws-{TENANT_A.id}-conn-wa-360dialog"]
    # the database got a hash, never the secret
    (bind,) = [a for n, a in w.repo.calls if n == "connection_bind"]
    assert bind["p_secret_hash"] and len(bind["p_secret_hash"]) == 64 and bind["p_provider"] == "360dialog" and bind["p_coexistence"] is True and KEY not in json.dumps(bind)
    # 360dialog was told where to post, with the connection id and the secret whose hash the database holds
    (hook,) = [r for r in w.seen if r.url.path == "/v1/configs/webhook"]
    sent = json.loads(hook.content)
    connection_id = (w.repo.bound or {})["connection_id"]
    assert sent["url"] == f"{BASE}/v1/webhooks/wa/{connection_id}"
    user, _, password = base64.b64decode(sent["headers"]["Authorization"].split(" ", 1)[1]).decode().partition(":")
    assert user == connection_id and hash_secret(password) == bind["p_secret_hash"]
    assert password not in r.text and password not in json.dumps(w.repo.calls, default=str)


def test_connect_needs_the_owner_and_the_second_factor() -> None:
    w = World()
    assert w.client.put(f"{T}/360dialog", json=CONNECT, headers=auth("a_owner", aal="aal1")).status_code == 403
    for user in ("a_admin", "a_sales", "a_viewer", "b_owner"):
        assert w.client.put(f"{T}/360dialog", json=CONNECT, headers=auth(user)).status_code in (403, 404), user
    assert w.client.put(f"{T}/360dialog", json=CONNECT).status_code == 401
    assert w.repo.bound is None and not w.store.secrets


def test_a_key_for_another_account_or_a_refused_key_binds_nothing() -> None:
    w = World()
    other = w.client.put(f"{T}/360dialog", json={**CONNECT, "waba_id": OTHER_WABA}, headers=auth("a_owner"))
    assert other.status_code == 422 and other.json()["error"]["code"] == "provider_credentials_rejected"
    bad = w.client.put(f"{T}/360dialog", json={**CONNECT, "api_key": "k-wrong-123456"}, headers=auth("a_owner"))
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "provider_credentials_rejected"
    assert w.repo.bound is None and not w.store.secrets


@pytest.mark.parametrize(("provider_status", "code", "http_status"), [(429, "provider_rate_limited", 429), (500, "provider_unavailable", 503)])
def test_a_provider_that_will_not_answer_is_a_closed_word(provider_status: int, code: str, http_status: int) -> None:
    w = World(handler=lambda r: httpx.Response(provider_status, json={}))
    r = w.client.put(f"{T}/360dialog", json=CONNECT, headers=auth("a_owner"))
    assert (r.status_code, r.json()["error"]["code"]) == (http_status, code) and w.repo.bound is None


def test_a_number_id_the_keys_account_does_not_hold_is_refused() -> None:
    w = World()
    r = w.client.put(f"{T}/360dialog", json={**CONNECT, "phone_number_id": OTHER_NUM}, headers=auth("a_owner"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "provider_credentials_rejected"
    silent = World(handler=lambda q: httpx.Response(200, json={"waba_id": int(WABA)}) if q.url.path == "/waba_webhook" else d360_handler()(q))
    assert silent.client.put(f"{T}/360dialog", json=CONNECT, headers=auth("a_owner")).status_code == 422, "360dialog did not list the numbers: fail closed"
    assert w.repo.bound is None and silent.repo.bound is None and not w.store.secrets and not silent.store.secrets


def test_junk_at_a_connections_address_cannot_use_up_its_allowance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(routes, "PER_CONNECTION", SlidingWindow(3, 60))
    w = World()
    for _ in range(10):
        assert w.post(CID, inbound_body(), good(secret="sec-wrong")).status_code == 401
    assert [w.post(CID, inbound_body(wamid=f"wamid.{i}"), good()).status_code for i in range(4)] == [200, 200, 200, 429], "only genuine posts count"


def test_bad_input_is_a_422() -> None:
    w = World()
    for body in ({**CONNECT, "api_key": "short"}, {**CONNECT, "api_key": "has a space in it"}, {**CONNECT, "waba_id": "abc"}, {**CONNECT, "phone_number_id": "1"}, {**CONNECT, "extra": 1}, {"api_key": KEY}):
        assert w.client.put(f"{T}/360dialog", json=body, headers=auth("a_owner")).status_code == 422, body


def test_a_workspace_with_a_meta_account_is_not_switched_silently() -> None:
    w = World()
    w.repo.bind_state_error = True
    r = w.client.put(f"{T}/360dialog", json=CONNECT, headers=auth("a_owner"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "wa_connection_exists" and not w.store.secrets


def test_connect_is_not_available_without_the_switch_the_store_or_an_https_address() -> None:
    for world in (World(switch=False), World(public=None), World(public="http://api.example.test")):
        r = world.client.put(f"{T}/360dialog", json=CONNECT, headers=auth("a_owner"))
        assert r.status_code == 409 and r.json()["error"]["code"] == "provider_not_available" and world.repo.bound is None


def test_the_state_never_shows_a_key_a_secret_or_a_hash() -> None:
    w = World()
    assert w.client.get(T, headers=auth("a_admin")).json()["configured"] is False
    w.client.put(f"{T}/360dialog", json=CONNECT, headers=auth("a_owner"))
    r = w.client.get(T, headers=auth("a_admin"))
    assert r.status_code == 200 and r.json()["configured"] is True and r.json()["key_available"] is True and r.json()["key_last4"] == "efgh"
    assert KEY not in r.text and "hash" not in r.text and "secret" not in r.text and "connection_id" not in r.text and str(w.repo.bound["connection_id"]) not in r.text  # type: ignore[index]
    assert w.client.get(T, headers=auth("a_sales")).status_code == 403 and w.client.get(T, headers=auth("a_viewer")).status_code == 403


def test_disconnect_switches_the_number_off_and_removes_the_key() -> None:
    w = World()
    assert w.client.post(f"{T}/360dialog/disconnect", headers=auth("a_owner")).json()["error"]["code"] == "provider_not_connected"
    w.client.put(f"{T}/360dialog", json=CONNECT, headers=auth("a_owner"))
    w.repo.account = {"configured": True, "status": "pending"}
    assert w.client.post(f"{T}/360dialog/disconnect", headers=auth("a_admin")).status_code == 403
    r = w.client.post(f"{T}/360dialog/disconnect", headers=auth("a_owner"))
    assert r.status_code == 200 and r.json() == {"connected": False}
    assert ("account_set_status", "disabled") in w.repo.calls and w.repo.account["status"] == "disabled"
    assert w.store.access(secret_name(TENANT_A.id, KEY_KIND)) is None


def test_a_secret_made_for_a_connection_is_long_random_and_hashed_with_sha256() -> None:
    first, second = new_secret(), new_secret()
    assert first != second and len(first) >= 40
    assert len(hash_secret(first)) == 64 and hash_secret(first) != first


def test_the_outbox_does_not_send_through_metas_door_for_a_provider_connection() -> None:
    """A provider connection's sending path is not wired to the outbox yet: its token reference names the connection, and Meta's adapter must not borrow a platform token for it."""
    from app.outbox.adapter import OutgoingMessage, SendContext
    from app.whatsapp.adapter import WhatsAppCloudAdapter
    from app.whatsapp.tokens import TokenResolver

    graph = FakeGraph()
    adapter = WhatsAppCloudAdapter(GraphClient("https://graph.example.test", "v25.0", client=httpx.Client(transport=graph.transport())), TokenResolver("fake-token"))
    message = OutgoingMessage(uuid.uuid4(), "+" + TO, "hi", "en", (), 1, SendContext(NUM, f"conn:{CID}", True, None))
    assert adapter.send(message) == SendResult(False, None, "not_configured") and graph.sent == [] and graph.refused == []
