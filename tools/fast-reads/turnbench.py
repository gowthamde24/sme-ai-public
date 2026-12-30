"""OPT-IN, never in CI (fast-reads, 30 Dec 2026). Run from services/ai-api: <venv>/bin/python ../../tools/fast-reads/turnbench.py

Call-turn answer time while pages load. One process, one event loop, like the API: a simulated live call turn = two database reads on the SHARED thread pool (anyio, like the call path)
+ a little CPU, every 50 ms; meanwhile N concurrent GET /today requests in a loop through the real route, each fake database read sleeping 25 ms (the measured round trip + SQL).
Modes: old (reads one after another, the cbc747ff code kept in the equivalence test) and new (side reads)."""
import asyncio, statistics, sys, time, uuid
sys.path.insert(0, '.')
import anyio, httpx
from fastapi import FastAPI
from types import SimpleNamespace
from app.today import routes
from app.auth.deps import get_runtime
from app.tenancy.models import Role
sys.path.insert(0, 'tests')
import test_fast_reads_today_same_answer as eq

DB_S = 0.025
class SlowToday(eq.Today):
    def today_summary(self, t, tid):
        time.sleep(DB_S * 3); return super().today_summary(t, tid)   # today_summary is ~3x a plain read
class SlowCalls(eq.Calls):
    def names(self, *a): time.sleep(DB_S * 2); return super().names(*a)   # list + corrected names
    def test_call_ids(self, *a): time.sleep(DB_S); return super().test_call_ids(*a)
    def call_back_numbers(self, *a): time.sleep(DB_S); return super().call_back_numbers(*a)
class SlowOutbox(eq.Outbox):
    def people(self, *a): time.sleep(DB_S * 2); return super().people(*a)
class SlowSent(eq.Sent):
    def today_count(self, *a): time.sleep(DB_S); return super().today_count(*a)

def make_app(mode):
    app = FastAPI()
    rt = SimpleNamespace(today=SlowToday(eq.raws()["full"]), calls=SlowCalls(), outbox=SlowOutbox(), send_on_request=SlowSent(2))
    ctx = eq.ctx(Role.OWNER)
    fn = routes.get_today if mode == "new" else eq.old_get_today
    @app.get("/today")
    def today():   # sync, runs on the shared pool like the real route
        return fn(ctx, rt).model_dump(mode="json")
    return app

def turn_db():
    time.sleep(0.010)   # a small database write/read of the call path

async def call(turns, stop):
    while not stop.is_set():
        t = time.perf_counter()
        await anyio.to_thread.run_sync(turn_db)
        sum(i * i for i in range(2000))   # a little CPU on the loop
        await anyio.to_thread.run_sync(turn_db)
        turns.append((time.perf_counter() - t) * 1000)
        await asyncio.sleep(0.05)

async def pages(client, n, stop, done):
    async def one():
        while not stop.is_set():
            t = time.perf_counter(); r = await client.get("/today"); assert r.status_code == 200
            done.append((time.perf_counter() - t) * 1000)
    await asyncio.gather(*(one() for _ in range(n)))

async def run(mode, n, seconds=8.0):
    app = make_app(mode); turns, done = [], []; stop = asyncio.Event()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://x") as client:
        tasks = [asyncio.create_task(call(turns, stop))] + ([asyncio.create_task(pages(client, n, stop, done))] if n else [])
        await asyncio.sleep(seconds); stop.set(); await asyncio.gather(*tasks)
    q = statistics.quantiles(turns, n=100)
    pg = statistics.quantiles(done, n=100) if len(done) > 2 else None
    print(f"{mode:3} pages={n:2}  call turn ms: p50 {q[49]:.1f}  p99 {q[98]:.1f}  worst {max(turns):.1f}  (n={len(turns)})" + (f"  | /today ms p50 {pg[49]:.0f} p90 {pg[89]:.0f} (n={len(done)})" if pg else ""))

for mode, n in (("new", 0), ("old", 12), ("new", 12), ("old", 1), ("new", 1)):
    asyncio.run(run(mode, n))
