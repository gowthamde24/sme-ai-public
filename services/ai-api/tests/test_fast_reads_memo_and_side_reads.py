"""fast-reads (30 Dec 2026): the bootstrap memo (app/hardening/request_memo.py) and the side-by-side reads (app/hardening/side_reads.py).

The memo must never give one person's or one workspace's answer to another, must live only inside the one bootstrap request, must remember only the listed read-only questions and only good answers.
The side reads must keep order and failures, run on their own small pool (never the shared thread pool of the routes and the live calls), stay bounded, and carry the request's context."""

# ruff: noqa: E501, S107

from __future__ import annotations

import contextvars
import threading
import time
import uuid
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi import APIRouter, FastAPI, Request
from fastapi.testclient import TestClient

from app.bootstrap import routes as bootstrap_routes
from app.hardening import request_memo, side_reads

BASE = "https://example.supabase.co/rest/v1"
TENANT_A = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
TENANT_B = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"


def req(path: str, token: str = "Bearer person-1", method: str = "POST", body: bytes = b'{"p_tenant_id":"' + TENANT_A.encode() + b'"}') -> httpx.Request:
    return httpx.Request(method, BASE + path, headers={"authorization": token, "apikey": "public"}, content=body if method == "POST" else None)


class Sender:
    def __init__(self, status: int = 200, delay: float = 0.0) -> None:
        self.status, self.delay, self.sent = status, delay, 0
        self.lock = threading.Lock()

    def __call__(self, request: httpx.Request) -> Any:
        def send() -> httpx.Response:
            with self.lock:
                self.sent += 1
                n = self.sent
            time.sleep(self.delay)
            return httpx.Response(self.status, json={"answer": n, "for": request.headers.get("authorization"), "url": str(request.url)}, request=request)
        return send


# ------------------------------------------------------------------------------------------------ the memo itself
def test_the_same_question_by_the_same_person_goes_to_the_database_once_and_each_asker_gets_its_own_copy() -> None:
    memo, sender = request_memo.Memo(), Sender()
    a = memo.ask(req("/rpc/workspace_modules"), sender(req("/rpc/workspace_modules")))
    b = memo.ask(req("/rpc/workspace_modules"), sender(req("/rpc/workspace_modules")))
    assert sender.sent == 1 and a.json() == b.json() and a is not b
    assert (memo.asked, memo.saved) == (1, 1)


@pytest.mark.parametrize(
    "other",
    [
        req("/rpc/workspace_modules", token="Bearer person-2"),   # another person
        req("/rpc/workspace_modules", body=b'{"p_tenant_id":"' + TENANT_B.encode() + b'"}'),   # the same person, another workspace
        req("/rpc/workspace_pack_get"),   # another question
    ],
    ids=["other_person", "other_workspace", "other_question"],
)
def test_another_person_another_workspace_or_another_question_never_gets_the_remembered_answer(other: httpx.Request) -> None:
    memo, sender = request_memo.Memo(), Sender()
    first = memo.ask(req("/rpc/workspace_modules"), sender(req("/rpc/workspace_modules")))
    second = memo.ask(other, sender(other))
    assert sender.sent == 2 and first.json()["answer"] == 1 and second.json()["answer"] == 2
    assert second.json()["for"] == other.headers["authorization"]


def test_the_membership_row_of_another_workspace_is_another_question() -> None:
    memo, sender = request_memo.Memo(), Sender()
    a = req("/memberships?select=role&tenant_id=eq." + TENANT_A, method="GET")
    b = req("/memberships?select=role&tenant_id=eq." + TENANT_B, method="GET")
    memo.ask(a, sender(a))
    memo.ask(b, sender(b))
    assert sender.sent == 2


@pytest.mark.parametrize("path,method", [("/rpc/today_summary", "POST"), ("/rpc/pricing_balance", "POST"), ("/rpc/agent_switch_set", "POST"), ("/tenants", "GET"), ("/memberships", "POST"), ("/memberships", "PATCH")])
def test_only_the_listed_read_only_questions_are_remembered(path: str, method: str) -> None:
    memo, sender = request_memo.Memo(), Sender()
    for _ in range(3):
        r = req(path, method=method)
        memo.ask(r, sender(r))
    assert sender.sent == 3 and memo.saved == 0


def test_a_question_without_the_callers_token_is_never_remembered() -> None:
    memo, sender = request_memo.Memo(), Sender()
    for _ in range(2):
        r = httpx.Request("POST", BASE + "/rpc/workspace_modules", content=b"{}")
        memo.ask(r, sender(r))
    assert sender.sent == 2


def test_a_failed_answer_is_not_remembered() -> None:
    memo, failing = request_memo.Memo(), Sender(status=503)
    memo.ask(req("/rpc/workspace_modules"), failing(req("/rpc/workspace_modules")))
    memo.ask(req("/rpc/workspace_modules"), failing(req("/rpc/workspace_modules")))
    assert failing.sent == 2


def test_two_askers_at_the_same_moment_share_one_database_call() -> None:
    memo, sender = request_memo.Memo(), Sender(delay=0.2)
    answers: list[Any] = []

    def ask() -> None:
        r = req("/rpc/lead_finder_allowance")
        answers.append(memo.ask(r, sender(r)).json())

    threads = [threading.Thread(target=ask) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sender.sent == 1 and len(answers) == 4 and all(a == answers[0] for a in answers)


def test_the_memo_exists_only_inside_opened_and_each_opening_is_a_new_empty_memo() -> None:
    assert request_memo.current() is None
    with request_memo.opened() as one:
        assert request_memo.current() is one
        with request_memo.opened() as two:
            assert request_memo.current() is two and two is not one
        assert request_memo.current() is one
    assert request_memo.current() is None


# ------------------------------------------------------------------------------------------------ end to end through GET /bootstrap
class Database:
    """Stands in for PostgREST behind httpx.Client: counts every call that really went out."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str]] = []
        self.lock = threading.Lock()

    def handler(self, request: httpx.Request) -> httpx.Response:
        with self.lock:
            self.calls.append((request.headers.get("authorization", ""), request.url.path, request.content.decode()))
        return httpx.Response(200, json={"who": request.headers.get("authorization"), "body": request.content.decode()})


def build(db: Database, tenant_of: dict[str, str]) -> TestClient:
    request_memo.install()
    client = httpx.Client(transport=httpx.MockTransport(db.handler), base_url=BASE)
    app = FastAPI()
    app.state.internal_token = "private-token"

    def member(request: Request) -> Any:
        tid = request.path_params["tenant_id"]
        return SimpleNamespace(tenant=SimpleNamespace(id=uuid.UUID(tid), name="Shop"), role="owner")

    app.dependency_overrides[bootstrap_routes.any_member] = member
    stub = APIRouter(prefix="/v1/tenants/{tenant_id}")

    def modules_of(request: Request, tenant_id: str) -> dict[str, Any]:   # a SYNC route, like the real ones: runs in the thread pool
        answer = client.post("/rpc/workspace_modules", json={"p_tenant_id": tenant_id}, headers={"authorization": request.headers.get("authorization", "")})
        body: dict[str, Any] = answer.json()
        return body

    for tail in ("", "/pack", "/modules", "/billing/access", "/billing/usage", "/billing/entitlements", "/ai-usage", "/workspace/profile", "/lead-finder/availability", "/me/profile", "/today", "/agents/status"):
        stub.add_api_route(tail, modules_of, methods=["GET"])
    app.include_router(bootstrap_routes.router)
    app.include_router(stub)

    @app.get("/v1/me")
    def me() -> dict[str, Any]:
        return {"me": True}

    @app.get("/v1/plain/{tenant_id}")
    def plain(request: Request, tenant_id: str) -> dict[str, Any]:
        return modules_of(request, tenant_id)

    return TestClient(app)


def test_inside_one_bootstrap_the_parts_share_one_answer_but_two_people_and_two_workspaces_never_do() -> None:
    db = Database()
    tc = build(db, {})
    one = tc.get(f"/v1/tenants/{TENANT_A}/bootstrap", headers={"authorization": "Bearer person-1"})
    assert one.status_code == 200
    assert len(db.calls) == 1, "twelve parts asked the same read-only question: one database call"
    assert all(p["data"]["who"] == "Bearer person-1" for p in one.json()["parts"].values() if p["ok"] and "who" in (p["data"] or {}))

    tc.get(f"/v1/tenants/{TENANT_A}/bootstrap", headers={"authorization": "Bearer person-2"})
    tc.get(f"/v1/tenants/{TENANT_B}/bootstrap", headers={"authorization": "Bearer person-1"})
    assert len(db.calls) == 3, "another person and another workspace each asked the database themselves"
    two = tc.get(f"/v1/tenants/{TENANT_A}/bootstrap", headers={"authorization": "Bearer person-2"}).json()
    assert all(p["data"]["who"] == "Bearer person-2" for p in two["parts"].values() if p["ok"] and "who" in (p["data"] or {}))
    assert {c[0] for c in db.calls} == {"Bearer person-1", "Bearer person-2"}
    assert len(db.calls) == 4, "a new bootstrap starts with an empty memo: nothing is kept between requests"


def test_outside_a_bootstrap_nothing_is_remembered() -> None:
    db = Database()
    tc = build(db, {})
    for _ in range(3):
        tc.get(f"/v1/plain/{TENANT_A}", headers={"authorization": "Bearer person-1"})
    assert len(db.calls) == 3


# ------------------------------------------------------------------------------------------------ side reads
def test_side_reads_keep_order_and_give_each_failure_back_in_its_place() -> None:
    def boom() -> int:
        raise ValueError("no")

    got = side_reads.together(lambda: 1, boom, lambda: 3)
    assert got[0].value() == 1 and got[2].value() == 3 and not got[1].ok
    with pytest.raises(ValueError, match="no"):
        got[1].value()


def test_side_reads_overlap_in_time() -> None:
    started = time.monotonic()
    side_reads.together(*(lambda: time.sleep(0.3) for _ in range(6)))
    assert time.monotonic() - started < 1.2, "six reads of 0.3 s side by side (about 0.3 s), not 1.8 s one after another; the margin is for a slow machine"


def test_side_reads_use_their_own_pool_never_the_shared_one_and_stay_bounded() -> None:
    names: list[str] = []
    running, peak = [0], [0]
    lock = threading.Lock()

    pool_started = threading.Event()

    def read() -> None:
        name = threading.current_thread().name
        with lock:
            names.append(name)
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        if name.startswith("side-read"):
            pool_started.set()
        time.sleep(0.05)
        with lock:
            running[0] -= 1

    def first() -> None:   # the caller always runs the first read itself: it holds until the pool has really started one (no timing guess), at most 5 s
        pool_started.wait(5)
        read()

    side_reads.together(first, *(read for _ in range(29)))
    pool_names = [n for n in names if n.startswith("side-read")]
    caller = threading.current_thread().name
    assert len(names) == 30 and all(n == caller or n.startswith("side-read") for n in names), "each read on the side-read pool or, when the pool had not started it yet, in the calling thread"
    assert pool_names and pool_started.is_set(), "the pool did take reads"
    assert not any(n.startswith("AnyIO") for n in names)
    assert peak[0] <= side_reads.SIDE_READ_THREADS + 1


def test_a_side_read_inside_a_side_read_runs_inline_and_never_waits_for_the_pool() -> None:
    def nested() -> str:
        time.sleep(0.02)
        return threading.current_thread().name

    on_the_pool = threading.Event()

    def outer() -> list[str]:
        if threading.current_thread().name.startswith("side-read"):
            on_the_pool.set()
        return [threading.current_thread().name] + [o.value() for o in side_reads.together(nested, nested)]

    def first_outer() -> list[str]:   # the caller's own outer read waits until the pool really runs one (no timing guess), at most 5 s
        on_the_pool.wait(5)
        return outer()

    started = time.monotonic()
    outs = side_reads.together(first_outer, *(outer for _ in range(side_reads.SIDE_READ_THREADS * 2 - 1)))
    took = time.monotonic() - started
    assert took < 5.0, f"twice as many outer reads as pool threads, each with nested reads, finished in {took:.2f} s: nobody waited for itself"
    on_pool = 0
    for o in outs:
        names = o.value()
        if names[0].startswith("side-read"):   # an outer read that ran ON the pool: its nested reads ran inline, in the same thread
            on_pool += 1
            assert len(set(names)) == 1, names
        # an outer read the caller ran itself (the first one, or one taken back) may hand its nested reads to the pool: any thread is fine there
    assert on_pool >= 1


def test_side_reads_carry_the_callers_context() -> None:
    var: contextvars.ContextVar[str] = contextvars.ContextVar("fast_reads_test", default="none")
    var.set("this-request")
    got = side_reads.together(*(lambda: var.get() for _ in range(3)))
    assert [g.value() for g in got] == ["this-request"] * 3


def test_installing_twice_with_the_timing_wrapper_on_top_never_stacks_a_second_memo_layer() -> None:
    from app.hardening import observe

    request_memo.install()
    observe.install_timing()
    request_memo.install()
    db = Database()
    client = httpx.Client(transport=httpx.MockTransport(db.handler), base_url=BASE)
    started = time.monotonic()
    with request_memo.opened() as memo:
        client.post("/rpc/workspace_modules", json={"p_tenant_id": TENANT_A}, headers={"authorization": "Bearer person-1"})
        client.post("/rpc/workspace_modules", json={"p_tenant_id": TENANT_A}, headers={"authorization": "Bearer person-1"})
    assert time.monotonic() - started < 2.0, "no layer waited for itself"
    assert len(db.calls) == 1 and (memo.asked, memo.saved) == (1, 1)


# ------------------------------------------------------------------------------------------------ review of #1867: packed (gzip) answers, a busy pool, a slow first asker
def _gzip_db(calls: list[str]) -> httpx.Client:
    import gzip
    import json as _json

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        name = request.url.path.rsplit("/", 1)[-1]
        body = gzip.compress(_json.dumps({"fn": name, "extra_search_paise": 4900, "per_month": 20}).encode())
        return httpx.Response(200, content=body, headers={"content-encoding": "gzip", "content-type": "application/json", "content-length": str(len(body))})

    return httpx.Client(transport=httpx.MockTransport(handler), base_url=BASE)


def test_a_packed_answer_is_replayed_unpacked_with_the_same_values_in_either_order() -> None:
    request_memo.install()
    calls: list[str] = []
    client = _gzip_db(calls)
    with request_memo.opened():
        for _ in range(3):   # the first asker and every later one
            got = client.post("/rpc/lead_finder_allowance", json={"p_tenant_id": TENANT_A}, headers={"authorization": "Bearer person-1"})
            assert got.status_code == 200 and got.json() == {"fn": "lead_finder_allowance", "extra_search_paise": 4900, "per_month": 20}
            assert "content-encoding" not in {k.lower() for k in got.headers} or got.json()   # readable either way
        first_modules = client.post("/rpc/workspace_modules", json={"p_tenant_id": TENANT_A}, headers={"authorization": "Bearer person-1"}).json()
        second_modules = client.post("/rpc/workspace_modules", json={"p_tenant_id": TENANT_A}, headers={"authorization": "Bearer person-1"}).json()
    assert first_modules == second_modules == {"fn": "workspace_modules", "extra_search_paise": 4900, "per_month": 20}
    assert calls == ["/rest/v1/rpc/lead_finder_allowance", "/rest/v1/rpc/workspace_modules"]


def test_through_the_bootstrap_a_packed_answer_gives_every_part_the_right_values() -> None:
    request_memo.install()
    calls: list[str] = []
    client = _gzip_db(calls)
    app = FastAPI()
    app.state.internal_token = "private-token"
    def member(request: Request) -> Any:
        return SimpleNamespace(tenant=SimpleNamespace(id=uuid.UUID(request.path_params["tenant_id"]), name="Shop"), role="owner")

    app.dependency_overrides[bootstrap_routes.any_member] = member
    stub = APIRouter(prefix="/v1/tenants/{tenant_id}")

    def twice(request: Request, tenant_id: str) -> dict[str, Any]:   # like lead finder: the same question twice in one part, and the same one as the other parts
        auth = {"authorization": request.headers.get("authorization", "")}
        a = client.post("/rpc/lead_finder_allowance", json={"p_tenant_id": tenant_id}, headers=auth).json()
        b = client.post("/rpc/lead_finder_allowance", json={"p_tenant_id": tenant_id}, headers=auth).json()
        return {"a": a["extra_search_paise"], "b": b["extra_search_paise"]}

    for tail in ("", "/pack", "/modules", "/billing/access", "/billing/usage", "/billing/entitlements", "/ai-usage", "/workspace/profile", "/lead-finder/availability", "/me/profile", "/today", "/agents/status"):
        stub.add_api_route(tail, twice, methods=["GET"])
    app.include_router(bootstrap_routes.router)
    app.include_router(stub)
    app.add_api_route("/v1/me", lambda: {"me": True}, methods=["GET"])
    body = TestClient(app).get(f"/v1/tenants/{TENANT_A}/bootstrap", headers={"authorization": "Bearer person-1"}).json()
    parts = {k: v for k, v in body["parts"].items() if k != "me"}
    assert all(p["ok"] and p["data"] == {"a": 4900, "b": 4900} for p in parts.values()), parts
    assert calls == ["/rest/v1/rpc/lead_finder_allowance"]


def test_a_busy_pool_never_makes_another_page_wait_for_it() -> None:
    hold = threading.Event()
    blocker = threading.Thread(target=lambda: side_reads.together(*(lambda: hold.wait(5) for _ in range(side_reads.SIDE_READ_THREADS * 2))))
    blocker.start()
    time.sleep(0.2)   # the pool is now full of slow reads of another page
    started = time.monotonic()
    got = side_reads.together(lambda: 1, lambda: 2, lambda: 3)
    took = time.monotonic() - started
    hold.set()
    blocker.join()
    assert [g.value() for g in got] == [1, 2, 3] and took < 2.0, f"three instant reads took {took:.2f} s behind a pool held for 5 s"


def test_a_second_asker_waits_about_two_seconds_for_a_slow_first_one_then_asks_itself() -> None:
    memo, slow = request_memo.Memo(), Sender(delay=6.0)
    results: dict[str, float] = {}

    def first() -> None:
        r = req("/rpc/workspace_modules")
        memo.ask(r, slow(r))

    t = threading.Thread(target=first)
    t.start()
    time.sleep(0.1)
    started = time.monotonic()
    fast = Sender()
    r = req("/rpc/workspace_modules")
    memo.ask(r, fast(r))
    results["second"] = time.monotonic() - started
    t.join()
    assert fast.sent == 1 and request_memo.WAIT_FOR_FIRST_S - 0.3 < results["second"] < request_memo.WAIT_FOR_FIRST_S + 2.5, results   # well under the slow first asker's 6 s


def test_when_the_deciding_first_read_fails_nobody_waits_for_the_others() -> None:
    hold = threading.Event()

    def refused() -> None:
        raise PermissionError("refused")

    started = time.monotonic()
    got = side_reads.together(refused, lambda: hold.wait(5), lambda: hold.wait(5), stop_if_first_fails=True)
    took = time.monotonic() - started
    hold.set()
    assert took < 1.0 and isinstance(got[0].error, PermissionError)
    assert all(isinstance(o.error, side_reads.NotWaitedFor) for o in got[1:])
    ok = side_reads.together(lambda: 1, lambda: 2, stop_if_first_fails=True)
    assert [o.value() for o in ok] == [1, 2], "a first read that succeeds changes nothing"
