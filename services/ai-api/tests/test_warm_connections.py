"""The first call after a pause (24 Dec 2026): the connections a call's reads need stay open between calls; the warm-up asks the same reads, for no shop; a connection the other side closed never costs
a read, one that is silently dead costs seconds at most, a write is never sent twice, and a warm-up that hangs never takes a thread a call needs."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import importlib
import json
import logging
import re
import socket
import ssl
import threading
import time
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from pydantic import SecretStr

from app import rpc_base
from app.browser_voice.limits import Limits
from app.rpc_base import RpcClient
from app.scheduler.session import PrincipalSession, SignInError
from app.telephony import greeting_audio as G
from app.telephony import inbound_routes as R
from app.telephony.inbound_store import CALL_READS, NO_SHOP, START_READS, InboundStore
from app.telephony.simulator import QueueWire, SimulatedVoicelink
from app.telephony.voicelink_routes import handle
from app.tenancy.repository import UpstreamError
from tests.test_dv_browser_voice import arun, until
from tests.test_ph_inbound import FakeStore
from tests.test_voicelink_route import CALL, LINE, OWNER, TOKEN, VL_LINE, service

READ, WRITE = "phone_fact_pack", "phone_call_begin"
CATALOGUE_TEST = Path(__file__).resolve().parents[3] / "supabase" / "tests" / "database" / "480_call_reads_only_read.test.sql"


class Database:
    """A pretend database server on this machine: counts connections, keeps what it was asked, and can close a connection when a request arrives on it (answers per connection: `answers`)."""

    def __init__(self, *, tls: ssl.SSLContext | None = None, handshake_s: float = 0.0) -> None:
        self._tls, self._handshake_s = tls, handshake_s
        self.connections = 0
        self.asked: list[tuple[str, dict[str, Any]]] = []
        self.answers: int | None = None   # after so many answers a connection is closed under the next request
        self.delay = 0.0
        self.silent = False   # ... or it stays open and never answers again
        self._socket = socket.create_server(("127.0.0.1", 0), backlog=64)
        self.url = f"{'https' if tls else 'http'}://127.0.0.1:{self._socket.getsockname()[1]}"
        threading.Thread(target=self._accept, daemon=True).start()

    def close(self) -> None:
        self._socket.close()

    def _accept(self) -> None:
        while True:
            try:
                conn, _ = self._socket.accept()
            except OSError:
                return
            self.connections += 1
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn: socket.socket) -> None:
        given = 0
        if self._tls is not None:
            time.sleep(self._handshake_s)
            try:
                conn = self._tls.wrap_socket(conn, server_side=True)
            except OSError:   # the client gave up during the handshake
                return
        with conn, conn.makefile("rb") as lines:
            while first := lines.readline():
                length = 0
                while (header := lines.readline()) not in (b"\r\n", b""):
                    if header.lower().startswith(b"content-length"):
                        length = int(header.split(b":")[1])
                body = json.loads(lines.read(length))
                self.asked.append((first.split()[1].decode().removeprefix("/rpc/"), body))
                if self.answers is not None and given >= self.answers:
                    if self.silent:
                        continue
                    return
                given += 1
                time.sleep(self.delay)
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 4\r\n\r\nnull")

    def names(self) -> list[str]:
        return [name for name, _ in self.asked]


@pytest.fixture
def database() -> Iterator[Database]:
    db = Database()
    yield db
    db.close()


def later(monkeypatch: pytest.MonkeyPatch, seconds: float) -> None:
    """The connection pool's clock goes on by `seconds`."""
    module: Any = importlib.import_module("httpcore._sync.http11")
    real = module.time.monotonic
    monkeypatch.setattr(module, "time", SimpleNamespace(monotonic=lambda: real() + seconds))


def test_a_read_finds_its_connection_open_after_a_minute_and_a_write_gets_a_new_one(database: Database, monkeypatch: pytest.MonkeyPatch) -> None:
    rpc = RpcClient(database.url, "k", reads=CALL_READS)
    rpc.call("t", READ, {})
    rpc.call("t", WRITE, {})
    assert database.connections == 2   # their own connections
    later(monkeypatch, 65)
    rpc.call("t", READ, {})
    assert database.connections == 2
    rpc.call("t", WRITE, {})
    assert database.connections == 3


def test_a_client_that_names_no_reads_is_as_before(database: Database, monkeypatch: pytest.MonkeyPatch) -> None:
    rpc = RpcClient(database.url, "k")
    rpc.call("t", READ, {})
    later(monkeypatch, 65)
    rpc.call("t", READ, {})
    assert database.connections == 2


def test_the_phone_server_names_its_reads() -> None:
    from app.config import Settings
    from app.telephony.wiring import build_phone_inbound

    settings = Settings(telephony_mode="sandbox", telephony_provider="voicelink", voicelink_ws_token="v" * 40, public_base_url="https://api.example.test", scheduler_email="s@example.test", scheduler_password=SecretStr("p" * 20))   # type: ignore[arg-type]
    service = build_phone_inbound(settings, "http://rest.invalid", "http://supabase.invalid", "anon")
    assert service is not None and service.store._rpc._reads == CALL_READS


def test_a_read_on_a_closed_connection_is_asked_once_more_and_answered(database: Database) -> None:
    rpc = RpcClient(database.url, "k", reads=CALL_READS)
    database.answers = 1
    rpc.call("t", READ, {})
    assert rpc.call("t", READ, {}) is None
    assert database.names() == [READ, READ, READ]   # answered, closed under the request, asked again


def test_a_read_is_never_asked_a_third_time(database: Database) -> None:
    rpc = RpcClient(database.url, "k", reads=CALL_READS)
    database.answers = 0
    with pytest.raises(UpstreamError):
        rpc.call("t", READ, {})
    assert database.names() == [READ, READ]


def test_a_write_on_a_closed_connection_is_never_sent_again(database: Database) -> None:
    rpc = RpcClient(database.url, "k", reads=CALL_READS)
    database.answers = 1
    rpc.call("t", WRITE, {})
    with pytest.raises(UpstreamError):
        rpc.call("t", WRITE, {})
    assert database.names() == [WRITE, WRITE]


def store_on(database: Database) -> InboundStore:
    return InboundStore(RpcClient(database.url, "k", reads=CALL_READS), SimpleNamespace(token=lambda: "t", invalidate=lambda: None))


@arun
async def test_the_warm_up_asks_what_a_call_asks_but_for_no_shop() -> None:
    db = Database()
    try:
        store = store_on(db)
        await G.DatabaseWarmer(store).round()
        warmed = db.asked[:]
        db.asked.clear()
        service: Any = SimpleNamespace(store=store, employees_on=True, monitor_allowed=False)
        tenant = uuid.uuid4()
        await R.gather_call_inputs(service, tenant)
        assert warmed[0] == ("phone_line_find", {"p_number": G.WARM_NUMBER})
        assert sorted(warmed[1:], key=str) == sorted(((name, {"p_tenant_id": NO_SHOP}) for name in START_READS), key=str)
        assert sorted(db.names()) == sorted(START_READS)   # a new read at the start of a call must come into START_READS
        assert store._packs == {} and store._lines == {}   # nothing remembered
    finally:
        db.close()


def test_a_failed_warm_up_read_stops_nothing(caplog: pytest.LogCaptureFixture) -> None:
    class Store:
        def line_find(self, number: str) -> None:
            return None

        def warm_read(self, name: str) -> None:
            raise UpstreamError("secret words")

    with caplog.at_level(logging.INFO):
        asyncio.run(G.DatabaseWarmer(Store()).round())
    assert f"keep_warm_reads_failed count={len(START_READS)}" in caplog.text and "secret words" not in caplog.text


def test_the_warm_up_can_only_read(database: Database) -> None:
    with pytest.raises(ValueError):
        store_on(database).warm_read(WRITE)
    assert database.asked == []


@arun
async def test_the_connections_are_opened_at_start_up_not_a_minute_later() -> None:
    db, stop = Database(), asyncio.Event()
    try:
        stop.set()
        await asyncio.wait_for(G.start_warm(SimpleNamespace(store=store_on(db), calls=None), object(), stop=stop), 5)
        assert len(db.asked) == 1 + len(START_READS)
    finally:
        db.close()


def test_the_time_of_each_read_is_logged_without_contents(caplog: pytest.LogCaptureFixture) -> None:
    tenant = uuid.uuid4()

    class Store:
        def talk_training(self, t: uuid.UUID) -> dict[str, Any]:
            return {"note": "private words"}

        def call_sound(self, t: uuid.UUID) -> None:
            raise RuntimeError("private failure")

    with caplog.at_level(logging.INFO):
        asyncio.run(R.gather_call_inputs(SimpleNamespace(store=Store(), employees_on=False, monitor_allowed=False), tenant))   # type: ignore[arg-type]
    line = next(r.getMessage() for r in caplog.records if r.getMessage().startswith("call_reads"))
    assert re.fullmatch(r"call_reads total_ms=\d+( (talk_training|call_sound)=\d+){2} fell_back=call_sound", line), line
    assert "private" not in caplog.text and str(tenant) not in caplog.text


def test_the_catalogue_test_covers_every_repeated_function() -> None:
    """supabase/tests/database/480 asks the REAL catalogue, after every migration and every patch made with pg_get_functiondef, whether each of these is STABLE. This keeps its list the same as the code's."""
    listed = re.findall(r"^\s*\('(\w+)'\)", CATALOGUE_TEST.read_text(encoding="utf-8"), re.M)
    assert sorted(listed) == sorted(CALL_READS)
    assert "phone_line_find" not in CALL_READS   # a call whose line is not found in time is refused: never on a connection that may be dead


@pytest.mark.parametrize("function", [READ, "employee_runtime"])
def test_a_read_on_a_silent_connection_is_answered_from_a_new_one_within_seconds(database: Database, function: str) -> None:
    rpc = RpcClient(database.url, "k", reads=CALL_READS)
    rpc.call("t", function, {})
    database.answers, database.silent = 1, True
    began = time.monotonic()
    assert rpc.call("t", function, {}) is None
    assert time.monotonic() - began < 5.0
    assert database.connections == 2


def test_the_second_try_never_takes_a_kept_connection(database: Database, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rpc_base, "READ_KEPT_S", 0.3)
    rpc = RpcClient(database.url, "k", reads=CALL_READS)
    database.delay = 0.2
    with ThreadPoolExecutor(2) as two:   # two reads at the same moment: two kept connections
        list(two.map(lambda _: rpc.call("t", READ, {}), range(2)))
    assert database.connections == 2
    database.delay, database.answers, database.silent = 0.0, 1, True   # now both are dead
    assert rpc.call("t", READ, {}) is None
    assert database.connections == 3


def test_a_write_keeps_its_twenty_seconds() -> None:
    rpc = RpcClient("http://rest.invalid", "k", reads=CALL_READS)
    assert (rpc._client.timeout.read, rpc._client.timeout.connect) == (20.0, 5.0)
    assert (rpc._read_client.timeout.read, rpc._new_client.timeout.read, rpc._read_client.timeout.connect, rpc._new_client.timeout.connect) == (3.0, 5.0, 5.0, 5.0)


def test_the_start_reads_are_answered_after_a_slow_handshake(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The first minute after a start, a busy CPU: every TLS handshake takes 2.5 s and the answers are quick. No read is lost and none is asked twice."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    now = datetime.now(UTC)
    made = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1).not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))]), critical=False).sign(key, hashes.SHA256()))
    cert = tmp_path / "pretend.pem"
    cert.write_bytes(made.public_bytes(serialization.Encoding.PEM) + key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    ours = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ours.load_cert_chain(cert)
    monkeypatch.setattr(httpx, "create_ssl_context", lambda: ssl.create_default_context(cafile=str(cert)))
    db = Database(tls=ours, handshake_s=2.5)
    try:
        asked: Any = SimpleNamespace(store=store_on(db), employees_on=True, monitor_allowed=False)
        asyncio.run(R.gather_call_inputs(asked, uuid.uuid4()))
        assert sorted(db.names()) == sorted(START_READS)
        assert db.connections == len(START_READS)
    finally:
        db.close()


def test_a_silent_write_is_sent_once(database: Database) -> None:
    rpc = RpcClient(database.url, "k", reads=CALL_READS, timeout=0.3)
    database.answers, database.silent = 0, True
    with pytest.raises(UpstreamError):
        rpc.call("t", WRITE, {})
    assert database.names() == [WRITE]


class Hanging(FakeStore):
    """The reads of the warm-up wait until the test lets them go; a call's own reads answer at once."""

    def __init__(self, *, line_too: bool) -> None:
        super().__init__(line=VL_LINE)
        self.let_go, self.line_too, self.hanging = threading.Event(), line_too, 0

    def line_find(self, number: str) -> dict[str, Any] | None:
        if number == G.WARM_NUMBER:
            if self.line_too:
                self.warm_read("line")
            return None
        return super().line_find(number)

    def warm_read(self, name: str) -> None:
        self.hanging += 1
        self.let_go.wait(30)

    def talk_training(self, tenant: uuid.UUID) -> None:
        return None


@pytest.mark.parametrize("line_too", [False, True])
def test_a_call_is_answered_while_every_warm_up_read_hangs(line_too: bool, caplog: pytest.LogCaptureFixture) -> None:
    async def go() -> None:
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(5))   # one CPU
        store, stop = Hanging(line_too=line_too), asyncio.Event()
        warming = asyncio.create_task(G.start_warm(SimpleNamespace(store=store, calls=None), object(), stop=stop))
        try:
            await until(lambda: store.hanging == (1 if line_too else len(START_READS)), 5)
            ours, theirs = QueueWire.pair()
            sim = SimulatedVoicelink(theirs, pace=0, call_id=CALL, caller=OWNER, to=LINE)
            began = time.monotonic()
            call = asyncio.ensure_future(handle(service(store=store), SimpleNamespace(limits=Limits()), None, TOKEN, ours, open_timeout=2.0))
            await sim.connect()
            await until(lambda: bool(sim.heard.marks), 5)   # the opening line was heard
            assert time.monotonic() - began < 3 and len(store.begun) == 1
            await sim.hang_up()
            await asyncio.wait_for(call, 10)
        finally:
            store.let_go.set()
            stop.set()
            warming.cancel()

    asyncio.run(go())


def test_a_warm_up_round_is_left_out_while_the_one_before_still_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(G, "WARM_WAIT_S", 0.1)

    async def go() -> None:
        store = Hanging(line_too=False)
        warmer = G.DatabaseWarmer(store)
        try:
            with pytest.raises(TimeoutError):
                await warmer.round()
            assert await warmer.round() is False and store.hanging == len(START_READS)
            store.let_go.set()
            await until(lambda: all(f.done() for f in warmer._running), 5)
            assert await warmer.round() is True
        finally:
            store.let_go.set()
            warmer.close()

    asyncio.run(go())


def test_a_warm_up_failure_is_no_alert_and_a_calls_failure_is(caplog: pytest.LogCaptureFixture) -> None:
    down = "http://127.0.0.1:9"   # nothing listens there
    store = InboundStore(RpcClient(down, "k", reads=CALL_READS), SimpleNamespace(token=lambda: "t", invalidate=lambda: None))
    signed_out = InboundStore(RpcClient(down, "k"), PrincipalSession(down, "k", "s@example.test", "p" * 12))
    with caplog.at_level(logging.INFO):
        for broken, error in ((store, UpstreamError), (signed_out, SignInError)):
            with pytest.raises(error):
                asyncio.run(G.DatabaseWarmer(broken).round())
    assert "unreachable" in caplog.text and max(r.levelno for r in caplog.records) == logging.INFO
    caplog.clear()
    with pytest.raises(UpstreamError):
        store.fact_pack(uuid.uuid4())
    assert [r.levelno for r in caplog.records if "unreachable" in r.getMessage()] == [logging.ERROR]


def test_a_call_goes_on_without_a_read_that_takes_too_long_and_names_it(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setattr(R, "CALL_READS_S", 0.3)
    let_go = threading.Event()
    store = SimpleNamespace(talk_training=lambda t: {"note": "x"}, fact_pack=lambda t: let_go.wait(30), employee_runtime=lambda *a: let_go.wait(30))

    async def go() -> R.CallInputs:
        began = time.monotonic()
        got = await R.gather_call_inputs(SimpleNamespace(store=store, employees_on=True, monitor_allowed=False), uuid.uuid4())   # type: ignore[arg-type]
        assert time.monotonic() - began < 2   # one limit for all, not one after another
        return got

    try:
        with caplog.at_level(logging.INFO):
            got = asyncio.run(go())
    finally:
        let_go.set()
    assert got.pack_raw is None and got.training == {"note": "x"}
    assert re.search(r"fell_back=(fact_pack,employee|employee,fact_pack)$", caplog.text, re.M) and "fact_pack_unreadable TimeoutError" in caplog.text


@pytest.mark.parametrize(("broken", "counted"), [("fact_pack", 1), ("employee_runtime", 1), ("monitored", 1), ("visit_slots", 0)])
def test_a_missing_read_that_changes_what_a_call_says_is_counted_as_a_warning(broken: str, counted: int, caplog: pytest.LogCaptureFixture) -> None:
    def fails(*_: Any) -> None:
        raise UpstreamError("private words")

    reads: dict[str, Any] = {name: (lambda *_: None) for name in ("fact_pack", "employee_runtime", "monitored", "visit_slots")}
    svc: Any = SimpleNamespace(store=SimpleNamespace(**{**reads, broken: fails}), employees_on=True, monitor_allowed=False)
    with caplog.at_level(logging.INFO):
        asyncio.run(R.gather_call_inputs(svc, uuid.uuid4()))
    lines = [r for r in caplog.records if r.getMessage().startswith("call_start_incomplete")]
    assert len(lines) == counted and all(r.levelno == logging.WARNING for r in lines)
    if counted:
        assert lines[0].getMessage() == f"call_start_incomplete count=1 reads={broken.removesuffix('_runtime')}"
    assert max(r.levelno for r in caplog.records) == logging.WARNING and "private" not in caplog.text


def test_the_employee_is_asked_together_with_the_others() -> None:
    """Asked last, it got no time when another read was slow: the wrong name, voice and opening, and its never-say words missing."""
    together = threading.Barrier(2)

    def meets(*_: Any) -> None:
        together.wait(5)

    svc: Any = SimpleNamespace(store=SimpleNamespace(fact_pack=meets, employee_runtime=meets), employees_on=True, monitor_allowed=False)
    asyncio.run(R.gather_call_inputs(svc, uuid.uuid4()))
    assert not together.broken


def test_ten_calls_at_once_do_not_wait_for_each_other() -> None:
    """On one CPU (5 shared threads): three calls whose reads all hang hold back none of the other seven, nor the shared threads."""
    let_go, slow = threading.Event(), [uuid.uuid4() for _ in range(3)]

    def read(tenant: uuid.UUID) -> None:
        if tenant in slow:
            let_go.wait(30)

    store = SimpleNamespace(talk_training=read, visit_slots=read, call_corrections=read, call_sound=read, fact_pack=read, monitored=read)
    svc: Any = SimpleNamespace(store=store, employees_on=False, monitor_allowed=False)

    async def go() -> None:
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(5))
        stuck = [asyncio.ensure_future(R.gather_call_inputs(svc, t)) for t in slow]
        try:
            await asyncio.sleep(0)
            await asyncio.wait_for(asyncio.gather(*(R.gather_call_inputs(svc, uuid.uuid4()) for _ in range(7))), 3)
            await asyncio.wait_for(asyncio.to_thread(lambda: None), 1)
            assert not any(t.done() for t in stuck)
        finally:
            let_go.set()
            await asyncio.gather(*stuck)

    asyncio.run(go())
