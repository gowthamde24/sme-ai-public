"""Sending through a provider connection (docs/contracts/wa-providers.md, section 5): the outbox's `whatsapp` adapter is a router. Meta's own messages go through the unchanged Meta adapter; a provider connection's
messages go through the registry's adapter, with the key of the message's own workspace and nothing else. Every check that decides WHETHER a message may leave still runs before any adapter call. No network."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from app.connector_vault import ConnectorVault
from app.outbound_http import GuardedHttp
from app.outbox.adapter import OutgoingMessage, SendContext, SendResult, TemplateRef
from app.outbox.service import MAX_SEND_ATTEMPTS, _send_context, dispatch_due
from app.whatsapp.adapter import WhatsAppCloudAdapter
from app.whatsapp.channel import Connection
from app.whatsapp.dialog360 import KEY_KIND
from app.whatsapp.factory import build_whatsapp_adapter
from app.whatsapp.fake_graph import FakeGraph
from app.whatsapp.graph import GraphClient
from app.whatsapp.metered import MeteredAdapter
from app.whatsapp.provider_send import ProviderRouter
from app.whatsapp.registry import ProviderRegistry, build_registry
from app.whatsapp.tokens import TokenResolver
from app.workspace_secrets import FakeSecretStore
from tests.fakes import TENANT_A, TENANT_B
from tests.suppression_fakes import CLEAR
from tests.test_wa_providers_layer import CID, KEY, NUM, PUBLIC, FakeProvider, d360_handler
from tests.test_whatsapp_units import MSG, PHONE, OneClaim, item

DIGITS = "919876543210"
TEMPLATE = TemplateRef("visit", "en", "Hi {{1}}", variables=("Ravi",))
CONN = f"conn:{CID}"


def message(ctx: SendContext | None, *, tenant: uuid.UUID | None = TENANT_A.id, body: str = "Your saree is ready.", media: tuple[Any, ...] = ()) -> OutgoingMessage:
    return OutgoingMessage(MSG, PHONE, body, "en", media, 1, ctx, tenant_id=tenant)


@dataclass
class Rig:
    name: str
    router: ProviderRouter
    ctx: Callable[..., SendContext]   # (window_open, template) -> the send context of this provider
    calls: Callable[[], int]   # how many calls reached the provider
    meta_calls: Callable[[], int]


def make_rig(kind: str) -> Rig:
    graph = FakeGraph()
    graph.inbound_from(DIGITS)
    graph.approve_template("visit", "en")
    meta = WhatsAppCloudAdapter(GraphClient("https://graph.example.test", "v25.0", client=httpx.Client(transport=graph.transport())), TokenResolver("fake-token"))
    seen: list[httpx.Request] = []
    vault = ConnectorVault(FakeSecretStore())
    vault.put(TENANT_A.id, KEY_KIND, {"api_key": KEY})
    http = GuardedHttp(resolver=PUBLIC, transport=httpx.MockTransport(d360_handler(seen)))
    registry = build_registry(frozenset({"360dialog"}), vault=vault, http=http)
    if kind == "fake":
        registry.register("fake", lambda c: FakeProvider())
    router = ProviderRouter(meta, registry)
    if kind == "meta":
        return Rig(kind, router, lambda window, template=None: SendContext(NUM, "ref", window, template), lambda: len(graph.sent), lambda: len(graph.sent))
    provider = "360dialog" if kind == "360dialog" else "fake"
    return Rig(kind, router, lambda window, template=None: SendContext(NUM, CONN, window, template, provider=provider), (lambda: len(seen)) if kind == "360dialog" else (lambda: 1), lambda: len(graph.sent))


@pytest.fixture(params=["meta", "360dialog", "fake"])
def rig(request: pytest.FixtureRequest) -> Rig:
    return make_rig(request.param)


def test_every_provider_sends_a_text_inside_the_window_and_a_template_outside(rig: Rig) -> None:
    text = rig.router.send(message(rig.ctx(True)))
    assert text.ok and text.adapter_message_id
    out = rig.router.send(message(rig.ctx(False, TEMPLATE)))
    assert out.ok and out.adapter_message_id


def test_the_window_and_the_template_rules_are_the_same_for_every_provider(rig: Rig) -> None:
    assert rig.router.send(message(rig.ctx(False))) == SendResult(False, None, "template_required")
    photo = (SimpleNamespace(),)
    assert rig.router.send(message(rig.ctx(False, TEMPLATE), media=photo)) == SendResult(False, None, "window_closed")
    assert rig.router.send(message(None)) == SendResult(False, None, "not_configured")
    # a template whose value cannot be sent is refused before any call
    bad = SendContext(NUM, rig.ctx(True).token_ref, False, TemplateRef("visit", "en", "x", variables=("   ",)), provider=rig.ctx(True).provider)
    before = rig.calls()
    assert rig.router.send(message(bad)) == SendResult(False, None, "rejected") and rig.calls() == before


def test_the_test_allow_list_fences_every_provider() -> None:
    for kind in ("meta", "360dialog"):
        rig = make_rig(kind)
        fence = frozenset({"910000000000"})   # the same fence goes to both senders, as the factory does
        fenced = ProviderRouter(WhatsAppCloudAdapter(rig.router._meta._graph, TokenResolver("fake-token"), fence), rig.router._registry, fence)  # noqa: SLF001
        before = rig.calls()
        assert fenced.send(message(rig.ctx(True))) == SendResult(False, None, "rejected") and rig.calls() == before, kind


def test_meta_messages_go_through_the_unchanged_meta_adapter_and_never_the_registry() -> None:
    rig = make_rig("meta")
    seen: list[str] = []
    rig.router._registry.register("360dialog", lambda c: seen.append("used") or FakeProvider())  # type: ignore[func-returns-value]  # noqa: SLF001
    assert rig.router.send(message(rig.ctx(True))).ok and seen == []
    direct = rig.router._meta.send(message(rig.ctx(True)))  # noqa: SLF001
    assert direct.ok


def test_a_provider_that_is_off_or_unknown_sends_nothing_and_is_never_replaced() -> None:
    graph = FakeGraph()
    graph.inbound_from(DIGITS)
    meta = WhatsAppCloudAdapter(GraphClient("https://graph.example.test", "v25.0", client=httpx.Client(transport=graph.transport())), TokenResolver("fake-token"))
    seen: list[httpx.Request] = []
    vault = ConnectorVault(FakeSecretStore())
    vault.put(TENANT_A.id, KEY_KIND, {"api_key": KEY})
    http = GuardedHttp(resolver=PUBLIC, transport=httpx.MockTransport(d360_handler(seen)))
    for registry in (build_registry(frozenset(), vault=vault, http=http), ProviderRegistry()):
        router = ProviderRouter(meta, registry)
        for provider in ("360dialog", "wati", "meta"):
            got = router.send(message(SendContext(NUM, CONN, True, provider=provider)))
            assert got == SendResult(False, None, "not_configured"), provider
    assert seen == [] and graph.sent == [] and graph.refused == [], "no provider call, and Meta's door was not used instead"


def test_a_malformed_connection_reference_or_a_message_without_a_workspace_sends_nothing() -> None:
    rig = make_rig("360dialog")
    for ref in ("conn:", "conn:not-a-uuid", "conn:" + "A" * 36, "ref"):
        assert rig.router.send(message(SendContext(NUM, ref, True, provider="360dialog"))) == SendResult(False, None, "not_configured"), ref
    assert rig.router.send(message(rig.ctx(True), tenant=None)) == SendResult(False, None, "not_configured")
    assert rig.calls() == 0


def test_the_key_of_another_workspace_is_never_used() -> None:
    seen: list[httpx.Request] = []
    vault = ConnectorVault(FakeSecretStore())
    vault.put(TENANT_B.id, KEY_KIND, {"api_key": KEY})   # only workspace B has a key
    http = GuardedHttp(resolver=PUBLIC, transport=httpx.MockTransport(d360_handler(seen)))
    router = ProviderRouter(WhatsAppCloudAdapter(GraphClient("https://g.example.test", "v25.0"), TokenResolver("t")), build_registry(frozenset({"360dialog"}), vault=vault, http=http))
    ctx = SendContext(NUM, CONN, True, provider="360dialog")
    assert router.send(message(ctx, tenant=TENANT_A.id)) == SendResult(False, None, "not_configured") and seen == [], "workspace A has no key: nothing is sent with B's"
    assert router.send(message(ctx, tenant=TENANT_B.id)).ok and seen[0].headers["d360-api-key"] == KEY


def test_photos_are_not_carried_through_a_provider_connection_yet() -> None:
    rig = make_rig("360dialog")
    assert rig.router.send(message(rig.ctx(True), media=(SimpleNamespace(),))) == SendResult(False, None, "rejected") and rig.calls() == 0


def test_a_voice_note_is_left_out_and_the_text_goes() -> None:
    from app.outbox.adapter import AudioClip

    rig = make_rig("360dialog")
    msg = message(rig.ctx(True))
    got = rig.router.send(OutgoingMessage(msg.message_id, msg.to_phone, msg.body, "en", (), 1, msg.wa, AudioClip(b"x", "audio/ogg", 1), TENANT_A.id))
    assert got.ok and rig.calls() == 1


# ------------------------------------------------------------------------------------------------------------------------ the outbox loop: retries and the checks that run first
def conn_item(attempts: int = 1, window: bool = True) -> dict[str, Any]:
    base = item(attempts)
    base["wa"] = {"phone_number_id": NUM, "token_ref": CONN, "window_open": window, "template": {"name": "visit", "language": "en", "body": "Hi {{1}}", "variables": ["Ravi"]}, "coexistence": False}
    return base


def router_with(handler: Callable[[httpx.Request], httpx.Response], seen: list[httpx.Request]) -> ProviderRouter:
    vault = ConnectorVault(FakeSecretStore())
    vault.put(TENANT_A.id, KEY_KIND, {"api_key": KEY})

    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    http = GuardedHttp(resolver=PUBLIC, transport=httpx.MockTransport(recording))
    return ProviderRouter(WhatsAppCloudAdapter(GraphClient("https://g.example.test", "v25.0"), TokenResolver("t")), build_registry(frozenset({"360dialog"}), vault=vault, http=http))


def test_the_database_note_names_the_provider() -> None:
    assert _send_context({"phone_number_id": NUM, "token_ref": CONN, "window_open": True}).provider == "360dialog"  # type: ignore[union-attr]
    assert _send_context({"phone_number_id": NUM, "token_ref": "ref", "window_open": True}).provider == "meta"  # type: ignore[union-attr]
    assert _send_context({"phone_number_id": NUM, "token_ref": CONN, "provider": "wati", "window_open": True}).provider == "wati"  # type: ignore[union-attr]


def test_a_sent_message_is_marked_sent_with_the_providers_id() -> None:
    seen: list[httpx.Request] = []
    port = OneClaim(conn_item())
    out = dispatch_due(port, router_with(d360_handler(), seen), "tok", TENANT_A.id, do_not_contact=CLEAR)
    assert (out.sent, out.failed, out.retry_later) == (1, 0, 0) and port.marks[0]["p_outcome"] == "sent" and port.marks[0]["p_adapter_message_id"] == "wamid.360"
    assert len(seen) == 1 and seen[0].headers["d360-api-key"] == KEY


@pytest.mark.parametrize(("status", "code", "retry"), [(429, "rate_limited", True), (503, "adapter_error", True), (401, "not_configured", False), (400, "rejected", False)])
def test_the_retry_path_is_the_outboxs_own(status: int, code: str, retry: bool) -> None:
    seen: list[httpx.Request] = []
    handler: Callable[[httpx.Request], httpx.Response] = lambda r: httpx.Response(status, json={"error": "provider words"})  # noqa: E731
    first = OneClaim(conn_item(1))
    out = dispatch_due(first, router_with(handler, seen), "tok", TENANT_A.id, do_not_contact=CLEAR)
    if retry:
        assert (out.sent, out.failed, out.retry_later) == (0, 0, 1) and first.marks == [], "not marked: the claim lapses and it is offered again"
        last = OneClaim(conn_item(MAX_SEND_ATTEMPTS))
        out = dispatch_due(last, router_with(handler, seen), "tok", TENANT_A.id, do_not_contact=CLEAR)
        assert (out.failed, out.retry_later) == (1, 0) and last.marks[0]["p_failure_code"] == code
    else:
        assert (out.failed, out.retry_later) == (1, 0) and first.marks[0]["p_failure_code"] == code


def test_a_listed_or_unknown_number_is_stopped_before_any_provider_call() -> None:
    for answer in ("listed", "unknown"):
        seen: list[httpx.Request] = []
        port = OneClaim(conn_item())
        out = dispatch_due(port, router_with(d360_handler(), seen), "tok", TENANT_A.id, do_not_contact=lambda t, tid, p, a=answer: a)  # type: ignore[misc]
        assert (out.sent, out.failed, out.retry_later) == (0, 0, 1) and seen == [] and port.marks == []


def test_the_window_closed_template_path_through_the_loop() -> None:
    seen: list[httpx.Request] = []
    port = OneClaim(conn_item(window=False))
    out = dispatch_due(port, router_with(d360_handler(), seen), "tok", TENANT_A.id, do_not_contact=CLEAR)
    assert out.sent == 1 and b'"type":"template"' in seen[0].content


# ------------------------------------------------------------------------------------------------------------------------ wiring, ledger and logs
def settings(**kw: Any) -> SimpleNamespace:
    base = {"whatsapp_access_token": SecretStr("tok-123456"), "whatsapp_access_tokens": None, "whatsapp_api_base": "https://graph.example.test", "whatsapp_graph_version": "v25.0", "whatsapp_allowed_recipients": None,
            "wa_providers": False, "wa_provider_360dialog": False}
    return SimpleNamespace(**{**base, **kw})


def test_with_the_switch_off_the_adapter_is_exactly_the_one_that_was_always_here() -> None:
    assert type(build_whatsapp_adapter(settings(wa_provider_360dialog=True))) is WhatsAppCloudAdapter
    assert type(build_whatsapp_adapter(settings(), FakeSecretStore())) is WhatsAppCloudAdapter


def test_with_the_switch_on_the_router_wraps_meta_and_keeps_its_name_and_fence() -> None:
    router = build_whatsapp_adapter(settings(wa_providers=True, wa_provider_360dialog=True, whatsapp_allowed_recipients="919876543210"), FakeSecretStore())
    assert isinstance(router, ProviderRouter) and router.name == "whatsapp"
    assert router.may_reach_last4("3210") and not router.may_reach_last4("9999")
    off = build_whatsapp_adapter(settings(wa_providers=True), FakeSecretStore())
    assert isinstance(off, ProviderRouter) and off.send(message(SendContext(NUM, CONN, True, provider="360dialog"))) == SendResult(False, None, "not_configured")
    no_store = build_whatsapp_adapter(settings(wa_providers=True, wa_provider_360dialog=True))
    assert no_store.send(message(SendContext(NUM, CONN, True, provider="360dialog"))) == SendResult(False, None, "not_configured"), "no secret store: no key, nothing sent"


def test_a_provider_connection_message_is_not_a_meta_usage_line() -> None:
    lines: list[Any] = []
    recorder = SimpleNamespace(record=lambda tenant, got, occurred_at=None: lines.extend(got))
    inner = SimpleNamespace(name="whatsapp", send=lambda m: SendResult(True, "wamid.1"))
    metered = MeteredAdapter(inner, recorder)
    metered.send(message(SendContext(NUM, CONN, True, provider="360dialog")))
    assert lines == []
    metered.send(message(SendContext(NUM, "ref", True)))
    assert len(lines) == 1


def test_nothing_secret_or_personal_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    seen: list[httpx.Request] = []
    with caplog.at_level("DEBUG"):
        router_with(lambda r: httpx.Response(500, json={}), seen).send(message(SendContext(NUM, CONN, True, provider="360dialog")))
        make_rig("360dialog").router.send(message(SendContext(NUM, CONN, True, provider="wati")))
    assert DIGITS not in caplog.text and KEY not in caplog.text and "saree" not in caplog.text and str(CID) not in caplog.text


def test_connection_fields_never_show_in_a_repr() -> None:
    assert "secret" not in repr(Connection(CID, TENANT_A.id, "360dialog", "1", "2", None, "abc"))
