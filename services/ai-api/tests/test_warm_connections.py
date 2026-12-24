"""The first call after a pause (24 Dec 2026): the connections a call's reads need stay open between calls; the warm-up asks the same reads, for no shop; a connection the other side closed never costs
a read, and a write is never sent twice."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import importlib
import json
import logging
import re
import socket
import threading
import types
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from app.rpc_base import RpcClient
from app.telephony import greeting_audio as G
from app.telephony import inbound_routes as R
from app.telephony.inbound_store import CALL_READS, NO_SHOP, START_READS, InboundStore
from app.tenancy.repository import UpstreamError
from tests.test_dv_browser_voice import arun

READ, WRITE = "phone_fact_pack", "phone_call_begin"
MIGRATIONS = Path(__file__).resolve().parents[3] / "supabase" / "migrations"


class Database:
    """A pretend database server on this machine: counts connections, keeps what it was asked, and can close a connection when a request arrives on it (answers per connection: `answers`)."""

    def __init__(self) -> None:
        self.connections = 0
        self.asked: list[tuple[str, dict[str, Any]]] = []
        self.answers: int | None = None   # after so many answers a connection is closed under the next request
        self._socket = socket.create_server(("127.0.0.1", 0), backlog=64)
        self.url = f"http://127.0.0.1:{self._socket.getsockname()[1]}"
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
        with conn, conn.makefile("rb") as lines:
            while first := lines.readline():
                length = 0
                while (header := lines.readline()) not in (b"\r\n", b""):
                    if header.lower().startswith(b"content-length"):
                        length = int(header.split(b":")[1])
                body = json.loads(lines.read(length))
                self.asked.append((first.split()[1].decode().removeprefix("/rpc/"), body))
                if self.answers is not None and given >= self.answers:
                    return
                given += 1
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
    monkeypatch.setattr(module, "time", types.SimpleNamespace(monotonic=lambda: real() + seconds))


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
    return InboundStore(RpcClient(database.url, "k", reads=CALL_READS), types.SimpleNamespace(token=lambda: "t", invalidate=lambda: None))


@arun
async def test_the_warm_up_asks_what_a_call_asks_but_for_no_shop() -> None:
    db = Database()
    try:
        store = store_on(db)
        await G.warm_database(store)
        warmed = db.asked[:]
        db.asked.clear()
        service: Any = types.SimpleNamespace(store=store, employees_on=False, monitor_allowed=False)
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
        asyncio.run(G.warm_database(Store()))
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
        await asyncio.wait_for(G.start_warm(types.SimpleNamespace(store=store_on(db), calls=None), object(), stop=stop), 5)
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
        asyncio.run(R.gather_call_inputs(types.SimpleNamespace(store=Store(), employees_on=False, monitor_allowed=False), tenant))   # type: ignore[arg-type]
    line = next(r.getMessage() for r in caplog.records if r.getMessage().startswith("call_reads"))
    assert re.fullmatch(r"call_reads total_ms=\d+( (talk_training|call_sound)=\d+){2}", line), line
    assert "private" not in caplog.text and str(tenant) not in caplog.text


def test_every_repeated_function_only_reads_in_the_database() -> None:
    """STABLE: PostgreSQL itself refuses a write in it. The newest definition counts."""
    volatility: dict[str, bool] = {}
    for path in sorted(MIGRATIONS.glob("*.sql")):
        for found in re.finditer(r"create\s+(?:or\s+replace\s+)?function\s+public\.(\w+)\s*\((.*?)\bas\s+\$", path.read_text(encoding="utf-8"), re.I | re.S):
            volatility[found[1]] = bool(re.search(r"\bstable\b", found[2], re.I))
    assert {name: volatility.get(name) for name in CALL_READS} == dict.fromkeys(CALL_READS, True)
    assert volatility[WRITE] is False
