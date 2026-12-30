"""OPT-IN, never in CI. Run from services/ai-api: <venv>/bin/python ../../tools/fast-reads/turnbench_today.py

Call-turn time while morning + jobs/today pages load (fakes, 25 ms a read). Old = one after another, new = side reads."""
import asyncio, statistics, sys, time, uuid
sys.path.insert(0, '.'); sys.path.insert(0, 'tests')
import anyio, httpx
from fastapi import FastAPI
from types import SimpleNamespace as N
import test_fast_today_same_answer as t
from app.jobs import listing, needs as needs_mod, routes as jobs_routes
from app.today import routes as today_routes
from app.tenancy.models import Role
DB=0.025
def slow(fn, k=1):
    def w(*a, **kw):
        time.sleep(DB*k); return fn(*a, **kw)
    return w
t.MORNING_RAW = t._morning_raw()
class SlowMorning(t.MorningRepo):
    morning = slow(t.MorningRepo.morning); today_summary = slow(t.MorningRepo.today_summary, 3)
readers = {k: slow(fn) for k, fn in t.fake_readers("ok").items()}
listing.READERS = readers
listing.metas_of = slow(lambda rt, tk, tid: {})
needs_mod.items_of = slow(lambda rt, tk, tid: [], 3)
def rt():
    return N(today=SlowMorning("ok","ok"), calls=None, ai_team=None, pricing=N(balance=slow(lambda tk,tid: {"balance_paise": 100})),
             visits=N(settings_get=slow(lambda tk,tid: {"is_default": False})), call_settings=t.CallSettings("set"),
             repository=N(get_assistant_name=slow(lambda tk,tid: "Meera")))
def make(mode):
    app = FastAPI(); c = t.ctx(Role.OWNER)
    @app.get("/morning")
    def m():
        r = rt(); return (today_routes.get_today_morning if mode=="new" else t.old_get_today_morning)(c, r).model_dump(mode="json")
    @app.get("/jobs")
    def j():
        r = rt(); req = N(headers={}); resp = (jobs_routes.jobs_today if mode=="new" else t.old_jobs_today)(req, c, r); return {"s": resp.status_code}
    return app
def turn_db(): time.sleep(0.010)
async def call(turns, stop):
    while not stop.is_set():
        s=time.perf_counter(); await anyio.to_thread.run_sync(turn_db); sum(i*i for i in range(2000)); await anyio.to_thread.run_sync(turn_db)
        turns.append((time.perf_counter()-s)*1000); await asyncio.sleep(0.05)
async def pages(client, n, stop, done):
    async def one(path):
        while not stop.is_set():
            s=time.perf_counter(); r=await client.get(path); assert r.status_code==200, r.text; done.setdefault(path,[]).append((time.perf_counter()-s)*1000)
    await asyncio.gather(*(one("/morning" if i%2 else "/jobs") for i in range(n)))
async def run(mode, n, seconds=8.0):
    turns, done = [], {}; stop=asyncio.Event()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=make(mode)), base_url="http://x") as client:
        for path in ("/morning", "/jobs"):   # warm-up: first-use imports and model builds out of the measurement
            await client.get(path)
        tasks=[asyncio.create_task(call(turns, stop))]+([asyncio.create_task(pages(client,n,stop,done))] if n else [])
        await asyncio.sleep(seconds); stop.set(); await asyncio.gather(*tasks)
    q=statistics.quantiles(turns, n=100)
    pg=" | ".join(f"{p} p50 {statistics.median(v):.0f} ms (n={len(v)})" for p,v in sorted(done.items()))
    print(f"{mode:3} pages={n:2} call turn p50 {q[49]:.1f} p99 {q[98]:.1f} worst3 {sorted(turns)[-3:]} | {pg}", flush=True)
for mode,n in (("new",0),("old",1),("new",1),("old",12),("new",12),("new",1),("new",12)):
    asyncio.run(run(mode,n))
