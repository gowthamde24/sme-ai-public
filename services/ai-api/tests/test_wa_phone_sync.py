"""WhatsApp coexistence: the two requests Meta wants within 24 hours (app/whatsapp/phone_sync.py), and the door that drops the old chats and contacts we never want (docs/contracts/whatsapp-coexistence.md).
The database's own rules are supabase/tests/database/440_wa_phone_sync_requests.test.sql; `Marks` below is the same rules in a few lines."""

# ruff: noqa: E501

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from app.config import Settings
from app.integrations.ratelimit import SlidingWindow
from app.tenancy.repository import TokenRejected, UpstreamError
from app.whatsapp import routes, webhook
from app.whatsapp.fake_graph import FakeGraph
from app.whatsapp.graph import GraphClient
from app.whatsapp.phone_sync import PhoneSync, build_phone_sync
from tests.fakes import TENANT_A
from tests.test_wa_embedded_signup import BODY, PNID, w  # noqa: F401 (the connected world)
from tests.test_whatsapp_routes import T, World
from tests.test_whatsapp_units import SECRET

TENANT = str(TENANT_A.id)
CONTACTS, HISTORY = (PNID, "smb_app_state_sync"), (PNID, "history")


class Marks:
    """The database's rules: a request is written down before it is made, settled for good, or opened again when refused (then later)."""

    def __init__(self, *, on: bool = True) -> None:
        self.on, self.asked, self.settled, self.later = on, set[str](), dict[str, Any](), False
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.down = 0   # how many answers cannot be saved
        self.rejects = False

    def call(self, token: str, function: str, args: dict[str, Any]) -> Any:
        self.calls.append((function, args))
        if self.rejects:
            raise TokenRejected("x")
        if function == "scheduler_wa_sync_claim":
            step = "contacts" if "contacts" not in self.asked else "history" if "contacts" in self.settled and "history" not in self.asked else None
            if not self.on or self.later or step is None:
                return None
            self.asked.add(step)
            return {"tenant_id": TENANT, "phone_number_id": PNID, "token_ref": "default", "step": step, "asked_at": f"2026-12-22T10:00:00.{len(self.calls):06d}+00:00"}
        if self.down:
            self.down -= 1
            raise UpstreamError("down")
        if args["p_outcome"] == "refused":
            self.asked.discard(args["p_step"])
            self.later = True
        else:
            self.settled[args["p_step"]] = (args["p_outcome"], args["p_request_id"])
        return {"outcome": "settled"}


class Tokens:
    def __init__(self, token: str | None = "platform-token") -> None:  # noqa: S107 - a made-up token
        self.token = token

    def get(self, ref: str) -> str | None:
        return self.token if ref == "default" else None


def meta() -> FakeGraph:
    return FakeGraph({"platform-token"})


def client(graph: FakeGraph) -> GraphClient:
    return GraphClient("https://graph.example.test", "v25.0", client=httpx.Client(transport=graph.transport()))


def sync(graph: FakeGraph, marks: Marks, tokens: Tokens | None = None) -> PhoneSync:
    return PhoneSync(client(graph), tokens or Tokens(), marks, sleep=lambda _s: None)


# ------------------------------------------------------------------------------------------------ the request itself
def test_the_request_is_the_one_meta_documents() -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"messaging_product": "whatsapp", "request_id": "R1"})

    graph = GraphClient("https://graph.example.test", "v25.0", client=httpx.Client(transport=httpx.MockTransport(answer)))
    got = graph.sync_app_data(PNID, "tok", "smb_app_state_sync")
    assert got.ok and got.body["request_id"] == "R1" and not got.unknown
    assert seen[0].method == "POST" and str(seen[0].url) == f"https://graph.example.test/v25.0/{PNID}/smb_app_data" and seen[0].headers["authorization"] == "Bearer tok"
    assert json.loads(seen[0].content) == {"messaging_product": "whatsapp", "sync_type": "smb_app_state_sync"}


@pytest.mark.parametrize(("answer", "unknown"), [
    (httpx.ConnectError("x"), False), (httpx.ConnectTimeout("x"), False), (httpx.PoolTimeout("x"), False),   # nothing was sent
    (httpx.ReadTimeout("x"), True), (httpx.WriteTimeout("x"), True), (httpx.RemoteProtocolError("x"), True),   # sent: Meta may have taken it
    (httpx.Response(502, text="bad gateway"), True), (httpx.Response(500, json={"error": {"code": 2}}), False), (httpx.Response(400, json={"error": {"code": 100}}), False), (httpx.Response(429, json={}), False),
])
def test_only_a_request_that_may_have_been_taken_is_unknown(answer: Any, unknown: bool) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if isinstance(answer, Exception):
            raise answer
        return answer  # type: ignore[no-any-return]

    got = GraphClient("https://graph.example.test", "v25.0", client=httpx.Client(transport=httpx.MockTransport(handler))).sync_app_data(PNID, "tok", "history")
    assert not got.ok and got.unknown is unknown


# ------------------------------------------------------------------------------------------------ order, once only, failures
def test_the_contacts_then_the_chats_each_once() -> None:
    graph, marks = meta(), Marks()
    assert sync(graph, marks).run("t") == 2 and graph.app_data == [CONTACTS, HISTORY]
    assert marks.settled == {"contacts": ("accepted", "FAKE-REQUEST-1"), "history": ("accepted", "FAKE-REQUEST-2")}
    assert sync(graph, marks).run("t") == 0 and graph.app_data == [CONTACTS, HISTORY]


def test_a_refused_first_request_is_made_again_later_and_the_second_waits_for_it() -> None:
    graph, marks = meta(), Marks()
    graph.app_data_answers = [(400, 100)]
    assert sync(graph, marks).run("t") == 0 and graph.app_data == [] and marks.settled == {}
    marks.later = False   # the wait is over
    assert sync(graph, marks).run("t") == 2 and graph.app_data == [CONTACTS, HISTORY]


def test_a_refused_second_request_never_repeats_the_first() -> None:
    graph, marks = meta(), Marks()
    real = graph._app_data

    def chats_refused(phone_number_id: str, p: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        return (500, {"error": {"code": 2}}) if p["sync_type"] == "history" else real(phone_number_id, p)

    graph._app_data = chats_refused  # type: ignore[method-assign]
    assert sync(graph, marks).run("t") == 1 and graph.app_data == [CONTACTS]
    graph._app_data = real  # type: ignore[method-assign]
    marks.later = False
    assert sync(graph, marks).run("t") == 1 and graph.app_data == [CONTACTS, HISTORY]


def test_a_shop_that_does_not_share_its_chats_is_a_normal_answer() -> None:
    graph, marks = meta(), Marks()
    marks.asked, marks.settled = {"contacts"}, {"contacts": ("accepted", "R")}
    graph.app_data_answers = [(400, 2593109)]
    assert sync(graph, marks).run("t") == 1 and marks.settled["history"] == ("not_shared", None)


def test_a_lost_answer_is_never_asked_for_again() -> None:
    taken: list[str] = []

    def lost(request: httpx.Request) -> httpx.Response:
        taken.append(json.loads(request.content)["sync_type"])
        raise httpx.ReadTimeout("no answer")

    graph, marks = GraphClient("https://graph.example.test", "v25.0", client=httpx.Client(transport=httpx.MockTransport(lost))), Marks()
    for _ in range(3):
        PhoneSync(graph, Tokens(), marks).run("t")
    assert taken == ["smb_app_state_sync"] and marks.settled == {} and marks.asked == {"contacts"}


def test_a_crash_after_metas_answer_does_not_ask_twice() -> None:
    graph, marks = meta(), Marks()
    marks.down = 99   # the answer cannot be saved, whatever is tried
    with pytest.raises(UpstreamError):
        sync(graph, marks).run("t")
    marks.down = 0
    assert sync(graph, marks).run("t") == 0 and graph.app_data == [CONTACTS], "written down before Meta was asked, so not asked again"


def test_an_answer_that_could_not_be_saved_at_once_is_saved_on_the_next_try() -> None:
    graph, marks = meta(), Marks()
    marks.down = 2
    assert sync(graph, marks).run("t") == 2 and graph.app_data == [CONTACTS, HISTORY]


def test_no_token_for_the_account_asks_nothing_and_leaves_it_open() -> None:
    graph, marks = meta(), Marks()
    assert sync(graph, marks, Tokens(None)).run("t") == 0 and graph.app_data == [] and marks.asked == set()


def test_a_request_id_in_another_shape_is_not_kept_but_the_mark_is() -> None:
    marks = Marks()
    graph = GraphClient("https://graph.example.test", "v25.0", client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"request_id": "two words"}))))
    assert PhoneSync(graph, Tokens(), marks).run("t") == 2 and marks.settled["contacts"] == ("accepted", None)


def test_nothing_that_names_a_shop_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        sync(meta(), Marks()).run("t")
        refused = meta()
        refused.app_data_answers = [(400, 100)]
        sync(refused, Marks()).run("t")
        sync(meta(), Marks(), Tokens(None)).run("t")
    ours = "\n".join(r.getMessage() for r in caplog.records)
    assert "settled" in ours and "did not take" in ours
    for secret in ("FAKE-REQUEST", PNID, TENANT, "platform-token"):
        assert secret not in ours


def test_it_is_off_with_the_switch_and_the_worker_builds_it_with_it() -> None:
    off = Settings(_env_file=None, api_env="development")   # type: ignore[call-arg]
    on = Settings(_env_file=None, api_env="development", whatsapp_coexistence=True)   # type: ignore[call-arg]
    assert build_phone_sync(off, "http://x", "k") is None and build_phone_sync(on, "http://x", "k") is not None


def test_the_api_asks_as_the_server_itself_or_leaves_it_to_the_worker() -> None:
    from types import SimpleNamespace

    from app.whatsapp.wiring import build_whatsapp

    config = SimpleNamespace(rest_url="http://x", anon_key="k", supabase_url="http://x")
    on = Settings(_env_file=None, api_env="development", whatsapp_coexistence=True, whatsapp_access_token="fake-token")   # type: ignore[call-arg, arg-type]
    off = Settings(_env_file=None, api_env="development", whatsapp_access_token="fake-token")   # type: ignore[call-arg, arg-type]
    assert build_whatsapp(on, config, server_token=lambda: "server").ask_phone_sync is not None
    assert build_whatsapp(on, config).ask_phone_sync is None and build_whatsapp(off, config, server_token=lambda: "server").ask_phone_sync is None


def test_a_failure_in_the_worker_never_stops_the_tick_but_a_refused_token_signs_in_again() -> None:
    from app.scheduler.worker import Worker

    worker = Worker.__new__(Worker)
    marks = Marks()
    marks.down = 99
    worker._phone_sync = sync(meta(), marks)
    worker._phone_sync_pass("t")
    marks.rejects = True
    with pytest.raises(TokenRejected):
        worker._phone_sync_pass("t")
    worker._phone_sync = None
    worker._phone_sync_pass("t")


# ------------------------------------------------------------------------------------------------ after Connect
def _ask(world: World, marks: Marks) -> None:
    object.__setattr__(world.runtime, "ask_phone_sync", lambda tenant: sync(world.graph, marks).run("server", str(tenant)))


def test_connecting_a_number_that_stays_in_the_app_asks_for_both(w: World) -> None:  # noqa: F811
    marks = Marks()
    _ask(w, marks)
    r = w.call("POST", T + "/whatsapp/connect", "a_owner", {**BODY, "coexistence": True})
    assert r.status_code == 200 and w.graph.app_data == [CONTACTS, HISTORY]
    assert marks.calls[0] == ("scheduler_wa_sync_claim", {"p_tenant_id": TENANT}), "only this business"
    assert "FAKE-REQUEST" not in r.text


def test_metas_own_word_that_the_number_is_in_the_app_counts(w: World) -> None:  # noqa: F811
    _ask(w, Marks())
    w.graph.phones[PNID] = {**w.graph.phones[PNID], "is_on_biz_app": True, "platform_type": "CLOUD_API"}
    assert w.call("POST", T + "/whatsapp/connect", "a_owner", BODY).status_code == 200 and w.graph.app_data == [CONTACTS, HISTORY]


def test_a_cloud_api_number_is_never_asked_about(w: World) -> None:  # noqa: F811
    marks = Marks()
    _ask(w, marks)
    assert w.call("POST", T + "/whatsapp/connect", "a_owner", BODY).status_code == 200
    assert w.graph.app_data == [] and marks.calls == []


def test_the_connect_stands_whatever_happens_to_the_requests(w: World, caplog: pytest.LogCaptureFixture) -> None:  # noqa: F811
    def boom(tenant: Any) -> None:
        raise RuntimeError(f"secret detail {tenant}")

    object.__setattr__(w.runtime, "ask_phone_sync", boom)
    r = w.call("POST", T + "/whatsapp/connect", "a_owner", {**BODY, "coexistence": True})
    assert r.status_code == 200 and r.json()["status"] == "active" and w.graph.templates_created, "and the templates still go"
    assert "secret detail" not in caplog.text and "RuntimeError" in caplog.text


def test_a_failed_connect_asks_nothing(w: World) -> None:  # noqa: F811
    marks = Marks()
    _ask(w, marks)
    assert w.call("POST", T + "/whatsapp/connect", "a_owner", {**BODY, "coexistence": True, "code": "AQB-another-code-0123456789"}).status_code == 409 and marks.calls == []


def test_the_account_says_why_meta_switched_it_off(w: World) -> None:  # noqa: F811
    w.call("POST", T + "/whatsapp/connect", "a_owner", BODY)
    assert w.call("GET", T + "/whatsapp/account", "a_owner").json()["disconnect_reason"] is None
    assert w.repo.account is not None
    w.repo.account.update(status="disabled", disconnect_reason="offboarded")
    assert w.call("GET", T + "/whatsapp/account", "a_owner").json()["disconnect_reason"] == "offboarded"


# ------------------------------------------------------------------------------------------------ the door
NAME, NUMBER, CHAT = "Private Person Zed", "919811122233", "our private words"
PATH = "/v1/webhooks/whatsapp"


def change(field: str, filler: int = 0) -> dict[str, Any]:
    if field == "history":
        inner: dict[str, Any] = {"history": [{"threads": [{"id": NUMBER, "messages": [{"from": NUMBER, "id": "wamid.old", "type": "text", "text": {"body": CHAT + ' "field":"messages" ' + "x" * filler}}]}]}]}
    else:
        inner = {"state_sync": [{"type": "contact", "contact": {"full_name": NAME + "x" * filler, "phone_number": NUMBER}, "action": "add"}]}
    return {"value": {"messaging_product": "whatsapp", "metadata": {"phone_number_id": PNID}, **inner}, "field": field}


def note(*changes: dict[str, Any]) -> bytes:
    return json.dumps({"object": "whatsapp_business_account", "entry": [{"id": "100000000000009", "changes": list(changes)}]}, separators=(",", ":")).encode()


BIG = webhook.MAX_BODY_BYTES + 100_000
ZERO = {"received": 0, "stored": 0, "optouts": 0, "statuses": 0, "duplicates": 0, "ignored": 0}


@pytest.fixture
def door(monkeypatch: pytest.MonkeyPatch) -> World:
    for name, limit in (("PER_ADDRESS", 1200), ("BAD_PER_ADDRESS", 20), ("OVERSIZED_PER_ADDRESS", 30)):
        monkeypatch.setattr(routes, name, SlidingWindow(limit, 60))
    world = World(app_secrets={"100000000000009": "their-own-secret"})
    object.__setattr__(world.runtime, "coexistence", True)
    return world


def post(world: World, body: bytes, secret: str | None = SECRET, *, pieces: bool = False) -> httpx.Response:
    headers = {"X-Hub-Signature-256": webhook.sign(body, secret)} if secret else {}

    def cut() -> Iterator[bytes]:   # no Content-Length: the size is only known by reading
        for i in range(0, len(body), 65_521):
            yield body[i : i + 65_521]

    return world.client.post(PATH, content=cut() if pieces else body, headers=headers)  # type: ignore[no-any-return]


@pytest.mark.parametrize("field", webhook.DROPPED_FIELDS)
@pytest.mark.parametrize("filler", [0, BIG])
@pytest.mark.parametrize("pieces", [False, True])
@pytest.mark.parametrize("secret", [SECRET, "their-own-secret"])
def test_old_chats_and_contacts_are_dropped_at_any_size_and_only_counted(door: World, caplog: pytest.LogCaptureFixture, field: str, filler: int, pieces: bool, secret: str) -> None:
    with caplog.at_level(logging.DEBUG, logger="app"):
        r = post(door, note(change(field, filler), change(field)), secret, pieces=pieces)
    assert r.status_code == 200 and r.json() == ZERO and door.repo.calls == []
    assert f"dropped {field}: 2" in caplog.text
    for private in (NAME, NUMBER, CHAT, "wamid.old", PNID, "100000000000009"):
        assert private not in caplog.text and private not in r.text


@pytest.mark.parametrize("filler", [0, BIG])
def test_a_wrong_signature_is_refused_at_any_size_and_counts_nothing(door: World, caplog: pytest.LogCaptureFixture, filler: int) -> None:
    body = note(change("history", filler))
    assert post(door, body, "wrong").status_code == 401 and post(door, body, None).status_code == 401 and post(door, body, "wrong", pieces=True).status_code == 401
    assert "dropped" not in caplog.text


def test_a_big_notification_with_anything_else_in_it_is_still_too_large(door: World) -> None:
    status = {"value": {"metadata": {"phone_number_id": PNID}, "statuses": [{"id": "wamid.1", "status": "read"}]}, "field": "messages"}
    assert post(door, note(change("history", BIG), status)).status_code == 413 and post(door, note(status, change("history", BIG)), pieces=True).status_code == 413
    assert post(door, b"{" + b" " * BIG + b"}").status_code == 413 and door.repo.calls == []


def test_a_small_one_keeps_what_is_not_dropped(door: World) -> None:
    status = {"value": {"metadata": {"phone_number_id": PNID}, "statuses": [{"id": "wamid.1", "status": "read", "timestamp": "1760000000"}]}, "field": "messages"}
    r = post(door, note(change("history"), status))
    assert r.status_code == 200 and r.json()["received"] == 1 and [c[0] for c in door.repo.calls] == ["ingest_status"]


def test_with_the_switch_off_a_big_one_is_refused_as_before(door: World) -> None:
    object.__setattr__(door.runtime, "coexistence", False)
    assert post(door, note(change("history", BIG))).status_code == 413 and post(door, note(change("history", BIG)), pieces=True).status_code == 413
    assert post(door, note(change("history"))).json() == ZERO


def test_there_is_an_end_to_what_is_read_and_how_often(door: World, monkeypatch: pytest.MonkeyPatch) -> None:
    body = note(change("history", BIG))
    monkeypatch.setattr(routes, "OVERSIZED_PER_ADDRESS", SlidingWindow(1, 60))
    assert [post(door, body).status_code for _ in range(2)] == [200, 429]
    assert door.client.post(PATH, content=b"x", headers={"content-length": str(webhook.MAX_DROPPED_BYTES + 1)}).status_code == 413
    monkeypatch.setattr(routes, "OVERSIZED_PER_ADDRESS", SlidingWindow(30, 60))
    monkeypatch.setattr(webhook, "MAX_DROPPED_BYTES", BIG)
    assert post(door, body, pieces=True).status_code == 413


@pytest.mark.parametrize("size", [1, 7, 50, 4096])
def test_a_field_name_cut_by_the_pieces_is_found_once(size: int) -> None:
    body = note(change("history"), change("smb_app_state_sync"), change("history"))
    scan = webhook.OversizedScan([SECRET])
    for i in range(0, len(body), size):
        scan.feed(body[i : i + size])
        assert len(scan._tail) <= webhook._FIELD_MAX, "nothing of it is held"
    assert scan.fields == {"history": 2, "smb_app_state_sync": 1} and scan.only_dropped() and scan.size == len(body)
    assert scan.signed(webhook.sign(body, SECRET)) and not scan.signed(webhook.sign(body, "wrong")) and not scan.signed(None)


def test_the_ordinary_size_of_the_door_is_unchanged() -> None:
    from app.hardening.headers import open_limit

    assert open_limit(PATH) == webhook.MAX_BODY_BYTES, "only the running app raises it, and only with the switch on"
