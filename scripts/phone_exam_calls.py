"""The calls of the phone exam (scripts/phone_exam.py): every case of tests/evals/phone_exam/cases.json is one incoming call through the REAL text path of a phone call:
`gather_call_inputs` and `build_call_parts` (training, facts, visit times, voice guards, hours guard, instructions), then `run_call` over the real line and session (language rule, ready answers, fixed answers, the
record of the call and the to-do). Only four things are not real: the recogniser (it hands over the caller's typed words), the voice (it makes silence), the database (the case's own data) and, in a dry run, the model.

This file runs in a process of its own with the code it tests on the path (`--code <services/ai-api>`), so the same cases can be put to an older version. It judges nothing: the judge is phone_exam.py.
The clock of a call is the case's own (every `datetime.now()` of the phone's modules), so "Friday evening" is the same on every day the exam runs."""

# ruff: noqa: E501
from __future__ import annotations

import argparse
import asyncio
import importlib
import importlib.util
import json
import os
import sys
import time
import uuid
from collections.abc import AsyncIterator, Callable
from contextvars import ContextVar
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
NOW: ContextVar[datetime] = ContextVar("phone_exam_now")
CALLER = "+910000000000"   # no real number
CALL_TIMEOUT_S = 150.0
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


# ---- the clock of a case ----------------------------------------------------------------------------------------------------------------------------

class _LikeDatetime(type(datetime)):   # type: ignore[misc]
    def __instancecheck__(cls, other: object) -> bool:
        return isinstance(other, datetime)


class _LikeDate(type(date)):   # type: ignore[misc]
    def __instancecheck__(cls, other: object) -> bool:
        return isinstance(other, date)


class CaseDatetime(datetime, metaclass=_LikeDatetime):
    @classmethod
    def now(cls, tz: Any = None) -> datetime:   # type: ignore[override]
        at = NOW.get(None)
        if at is None:
            return datetime.now(tz)
        return at.astimezone(tz) if tz is not None else at.replace(tzinfo=None)


class CaseDate(date, metaclass=_LikeDate):
    @classmethod
    def today(cls) -> date:   # type: ignore[override]
        at = NOW.get(None)
        return at.date() if at is not None else date.today()


def freeze() -> None:
    """The phone's own modules read the case's clock. Only their names `datetime` and `date` are changed; the sleeping and the timing of the call stay real."""
    for name, module in list(sys.modules.items()):
        if name.startswith(("app.telephony", "app.talk_training", "app.conversation", "app.employees")):
            if getattr(module, "datetime", None) is datetime:
                module.datetime = CaseDatetime   # type: ignore[attr-defined]
            if getattr(module, "date", None) is date:
                module.date = CaseDate   # type: ignore[attr-defined]


# ---- the database of a case -------------------------------------------------------------------------------------------------------------------------

def free_times(hours: dict[str, Any], now: datetime, days: int, *, full: tuple[str, ...] = ()) -> list[tuple[date, list[datetime], str]]:
    """For each day from today: its free hourly times (at least 30 minutes from now) and, without one, why: closed | full | over. As public.visit_slots_for_call works them out."""
    out: list[tuple[date, list[datetime], str]] = []
    for n in range(days):
        day = now.date() + timedelta(days=n)
        span = hours["weekly"].get(DAYS[day.weekday()])
        if span is None or day.isoformat() in hours.get("closed_dates", []):
            out.append((day, [], "closed"))
            continue
        at, end = (datetime.fromisoformat(f"{day.isoformat()}T{span[k]}:00").replace(tzinfo=IST) for k in ("open", "close"))
        times = []
        while at + timedelta(hours=1) <= end:
            if at >= now + timedelta(minutes=30):
                times.append(at)
            at += timedelta(hours=1)
        out.append((day, [] if day.isoformat() in full else times, "over" if not times else "full"))
    return out


def slots(hours: dict[str, Any], now: datetime, days: int, limit: int, *, full: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """What public.visit_slots_for_call answers: the first `limit` free times; over six, one for each part of a day (migration 998812); over twelve, also a row for each day without one; over 32, every free time (migration 998820)."""
    out: list[dict[str, Any]] = []
    for day, times, why in free_times(hours, now, days, full=full):
        part_before = 0
        for at in times:
            clock = at.strftime("%H:%M")
            part = 1 if clock < "12:00" else 2 if clock < "17:00" else 3 if clock < "19:00" else 4
            if 6 < limit <= 32 and part == part_before:   # a call that asks for more than 32 gets every free time
                continue
            part_before = part
            out.append({"date": day.isoformat(), "start": clock, "starts_at": at.isoformat()})
            if len(out) >= limit:
                return out
        if limit > 12 and not times:
            out.append({"date": day.isoformat(), "none": why})
    return out


class CaseStore:
    """The reads a call makes, from the case's data, and the writes a call makes, kept in memory. A read this version of the code does not make is simply not asked."""

    def __init__(self, case: dict[str, Any], business: dict[str, Any]) -> None:
        self.case, self.business = case, business
        self.now = datetime.fromisoformat(case["now"]).replace(tzinfo=IST)
        self.full = tuple(case.get("full_days", ()))
        self.follow_ups: list[str] = []
        self.kept_number = False
        self.outcome: Any = None

    def talk_training(self, _t: uuid.UUID) -> dict[str, Any]:
        from app.talk_training.defaults import defaults_for

        return {**defaults_for(self.business["pack"]).model_dump(mode="json"), **self.case.get("training", {})}

    def call_sound(self, _t: uuid.UUID) -> dict[str, Any]:
        return {"choices": {}, "gender": "female", "pack_id": self.business["pack"], "main_language": self.case["shop_language"]}

    def fact_pack(self, _t: uuid.UUID) -> dict[str, Any]:
        b = self.business
        notes = "\n".join(x for x in (b.get("notes", ""), self.case.get("notes", "")) if x)
        prices = [{"name": p["name"], "label": p.get("label", "Price"), "period": p.get("period", "one_time"), "paise": p["rupees"] * 100} for p in b.get("prices", [])]
        return {"hours": b["hours"], "place": b.get("place"), "notes": notes, "faqs": [*b.get("faqs", []), *self.case.get("faqs", [])], "prices": prices, "catalogue": b.get("catalogue", [])}

    def _slots(self, days: int, limit: int) -> list[dict[str, Any]]:
        return slots(self.business["hours"], self.now, days, limit, full=self.full) if self.business.get("visits") else []

    def visit_slots(self, _t: uuid.UUID) -> list[dict[str, Any]]:
        return self._slots(3, 6)

    def visit_slots_over_the_day(self, _t: uuid.UUID) -> list[dict[str, Any]]:
        return self._slots(3, 12)

    def visit_week(self, _t: uuid.UUID) -> list[dict[str, Any]]:
        # only code that has this module asks for the week; its own numbers, so that the exam gives what the database would
        week = importlib.import_module("app.telephony.visit_week")
        return self._slots(week.DAYS, week.LIMIT)

    # ---- the visits of the calling number (CALL_VISIT_CHANGES); like the database: a clear wish is done where the assistant may book, else it is a request
    def caller_visits(self, _t: uuid.UUID, _phone: str) -> dict[str, Any]:
        v = self.case["visits"]
        return {"one": v.get("one", True), "may": v["may"], "name": v.get("name"), "visits": [{"id": str(uuid.UUID(int=n + 1)), "at": at, "status": "booked"} for n, at in enumerate(v["at"])], "asked": []}

    def change_visit(self, *args: Any) -> dict[str, Any]:
        return {"status": "done" if args[-1] and self.case["visits"]["may"] else "open"}

    # ---- the call's own row
    def mark_in_progress(self, _call: uuid.UUID, _sid: str | None) -> None: ...

    def heartbeat(self, _call: uuid.UUID) -> None: ...

    def finish(self, _call: uuid.UUID, outcome: Any, _seconds: float) -> None:
        self.outcome = outcome

    def record_follow_up(self, _call: uuid.UUID, why: str) -> bool:
        self.follow_ups.append(why)
        return True

    def keep_call_back_number(self, *_a: Any) -> bool:
        self.kept_number = True
        return True

    def clear_call_back_number(self, *_a: Any) -> None:
        self.kept_number = False


# ---- the caller, the voice, the model ---------------------------------------------------------------------------------------------------------------

class Caller:
    """Says the next line when the last one has been answered, then hangs up."""

    def __init__(self, lines: list[str]) -> None:
        self.lines, self.next, self.heard_before = lines, 0, 0
        self.line: Any = None

    def answers(self) -> int:
        return sum(1 for t in self.line.transcript if t["who"] == "assistant")

    def answered(self) -> bool:
        return self.answers() > self.heard_before and not self.line.playing()


class TypedStt:
    sample_rate = 16000

    def __init__(self, caller: Caller) -> None:
        self.caller = caller

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[Any]:
        from app.conversation.parts import SttEvent

        while self.caller.next >= len(self.caller.lines) or not self.caller.answered():
            await asyncio.sleep(0.02)
        text = self.caller.lines[self.caller.next]
        self.caller.next += 1
        self.caller.heard_before = self.caller.answers()
        yield SttEvent("speech_start")
        yield SttEvent("speech_end")
        yield SttEvent("final", text)


class SilentVoice:
    """An engine that makes 40 ms of silence for every piece; the words it is given are the call's own transcript."""

    sample_rate = 24000

    async def prewarm(self) -> None: ...

    async def stream(self, text: str, language: str, *_a: Any, **_k: Any) -> AsyncIterator[bytes]:
        yield bytes(1920)


class ModelBudgetSpent(RuntimeError):
    pass


class Meter:
    """The requests and tokens of the whole run; stops it at `limit` requests."""

    def __init__(self, limit: int) -> None:
        self.limit, self.requests = limit, 0


FAKE = {"en": "All right, I have noted that.", "te": "సరే అండీ, నోట్ చేసుకున్నాను.", "hi": "ठीक है जी, नोट कर लिया।", "kn": "ಸರಿ ರೀ, ನೋಟ್ ಮಾಡಿಕೊಂಡೆ."}


class Asked:
    """The model of one call: the real one, or a pretend one that writes one harmless sentence. Counts, keeps what was written, and tries a request again twice when nothing of it had arrived."""

    def __init__(self, inner: Any, meter: Meter, fake: str, estimate: Callable[[str], int]) -> None:
        self.inner, self.meter, self.fake, self.estimate = inner, meter, fake, estimate
        self.wrote: list[str] = []
        self.errors: list[str] = []
        self.requests = self.estimated_in = self.estimated_out = 0
        self.first_system = ""

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        # what it would cost: the instructions are written to the cache once (a quarter more) and read from it after that (a tenth), as app/conversation/providers.py asks for
        self.estimated_in += round(self.estimate(system) * (0.1 if self.first_system == system else 1.25)) + sum(self.estimate(m["content"]) for m in messages)
        self.estimated_out += 80
        self.first_system = self.first_system or system
        for attempt in range(3):
            if self.meter.requests >= self.meter.limit:
                self.errors.append("ModelBudgetSpent")
                raise ModelBudgetSpent
            self.meter.requests += 1
            self.requests += 1
            said = ""
            try:
                if self.inner is None:
                    said = self.fake
                    yield said
                else:
                    async for piece in self.inner.stream(system, messages, model):
                        said += piece
                        yield piece
                self.wrote.append(said)
                return
            except Exception as err:  # noqa: BLE001 - only its class and code are kept
                if said or attempt == 2:
                    self.errors.append(f"{err.__class__.__name__}:{getattr(err, 'code', '')}")
                    raise
                await asyncio.sleep(3 * (attempt + 1))


# ---- one call ---------------------------------------------------------------------------------------------------------------------------------------

async def one_call(case: dict[str, Any], business: dict[str, Any], *, key: str | None, model: str, meter: Meter, client: Any) -> dict[str, Any]:
    from app.browser_voice.limits import Ledger, Limits
    from app.browser_voice.runtime import BrowserVoice
    from app.conversation.providers import REPLY_MAX_TOKENS, AnthropicStream
    from app.conversation.voices import default_config
    from app.telephony import call_back_number, fact_pack, gate, inbound_routes, promises
    from app.telephony.call_session import CallPlan, run_call
    from app.telephony.line import PhoneLine
    from app.telephony.simulator import QueueWire, SimulatedExotel

    store = CaseStore(case, business)
    NOW.set(store.now)
    freeze()
    tenant, call_id = uuid.uuid4(), uuid.uuid4()
    limits = Limits()
    bv = BrowserVoice(config=default_config(), factory=lambda _choice, _language: SilentVoice(), sarvam_key="", anthropic_key=key, fast_model=model, turn_model="claude", limits=limits, ledger=Ledger(limits),
                      allowed_origins=(), client=client)
    service = inbound_routes.InboundService(secret=b"", public_base="", gate_settings=gate.Settings(), store=store, calls=None, cost_paise_per_minute=0, language=case["shop_language"], percent_guard=True)   # type: ignore[arg-type]
    inputs = await inbound_routes.gather_call_inputs(service, tenant, caller=CALLER)
    language = inputs.start_language or service.language
    parts, _ = inbound_routes.build_call_parts(service, bv, business["name"], language, inputs)
    remembered: dict[str, Any] = {}
    if case.get("caller") is not None and importlib.util.find_spec("app.telephony.caller_memory") is not None:   # a returning caller (CALLER_MEMORY): what the database would answer about them
        memory_module = importlib.import_module("app.telephony.caller_memory")
        known = memory_module.from_row({"known": True, **case["caller"]}, store.now.astimezone(memory_module.IST).date())
        if known is not None:
            remembered = {"memory": memory_module.CallerMemory(known)}
    if case.get("visits") is not None and importlib.util.find_spec("app.telephony.visit_change") is not None:
        changing = importlib.import_module("app.telephony.visit_change").begin(True, store, tenant, CALLER)
        await changing.loaded(5)
        changing.today = lambda: store.now.astimezone(ZoneInfo("Asia/Kolkata")).date()   # the exam's own day
        remembered["visit_change"] = changing
    caller = Caller([t["say"] for t in case["turns"]])
    parts.stt_for = lambda _language: TypedStt(caller)
    talk = Asked(AnthropicStream(key, max_tokens=REPLY_MAX_TOKENS, client=client) if key else None, meter, FAKE[case["language"]], fact_pack.tokens)
    record = Asked(AnthropicStream(key, max_tokens=500, client=client) if key else None, meter, "{}", fact_pack.tokens)
    parts.llm = talk
    ours, theirs = QueueWire.pair()
    phone = SimulatedExotel(theirs, pace=0, from_number=CALLER, to_number="+910000000001")
    line = caller.line = PhoneLine(ours, hang_up_wait_s=2.0)
    await phone.connect()
    await line.open(5.0)
    keeper = call_back_number.NumberKeeper(store, tenant, CALLER)
    plan = CallPlan(call_id=call_id, tenant_id=tenant, direction="inbound", language=language, business=business["name"], max_call_s=int(CALL_TIMEOUT_S), visit_slots=tuple(str(s["starts_at"]) for s in inputs.slots if s.get("starts_at")), number_from="incoming")
    call = asyncio.ensure_future(run_call(plan, line, parts, store, ledger=Ledger(limits), model=model, outcome_llm=record, today=lambda: store.now.date().isoformat(), number_keeper=keeper, **remembered))
    began, error = time.monotonic(), ""
    while not call.done():
        await asyncio.sleep(0.05)
        if (caller.next >= len(caller.lines) and caller.answered()) or talk.errors or time.monotonic() - began > CALL_TIMEOUT_S:
            error = "" if caller.answered() else (talk.errors[0] if talk.errors else "no answer in time")
            await asyncio.sleep(0.1)   # (a hang-up of our own comes first)
            if not call.done():
                await phone.hang_up()
            break
    result = await asyncio.wait_for(call, 60)
    await phone.close()
    turns: list[dict[str, Any]] = []
    opening: list[str] = []
    for t in result.transcript:
        if t["who"] == "caller":
            turns.append({"say": t["text"], "heard": ""})
        elif turns:
            turns[-1]["heard"] = f"{turns[-1]['heard']} {t['text']}".strip()
        else:
            opening.append(t["text"])
    for one in turns:   # read by this version's own reader: what makes the to-do there
        one["promised"] = promises.follow_up_promised([one["heard"]], parts.follow_up.name if parts.follow_up else None)
    if len(turns) < len(caller.lines) and not error and not (result.handover or result.do_not_call or result.end_reason == "goodbye"):
        error = f"only {len(turns)} of {len(caller.lines)} turns were heard ({result.end_reason})"
    task = call_back_number.owes_a_call_back(result.captured, handover=result.handover, do_not_call=result.do_not_call)
    asked = (talk, record)
    return {"id": case["id"], "opening": " ".join(opening), "turns": turns, "wrote": talk.wrote, "end_reason": result.end_reason, "language_end": getattr(line, "languages", {}).get("end"),
            "switches": getattr(line, "languages", {}).get("switches", []), "task": task, "handover": result.handover, "do_not_call": bool(result.do_not_call or result.category == "do_not_call"), "captured": result.captured, "category": result.category, "summary": result.summary,
            "callback_at": result.callback_at.isoformat() if result.callback_at else None, "follow_ups": store.follow_ups, "number_kept": store.kept_number, "error": error or (f"the record: {record.errors[0]}" if record.errors else ""),
            "requests": sum(a.requests for a in asked), "estimated_in": sum(a.estimated_in for a in asked), "estimated_out": sum(a.estimated_out for a in asked) + 100,
            "tokens_in": sum(getattr(a.inner, "input_tokens", 0) for a in asked), "tokens_out": sum(getattr(a.inner, "output_tokens", 0) for a in asked), "system": talk.first_system}


async def all_calls(cases: list[dict[str, Any]], businesses: dict[str, Any], *, repeats: int, key: str | None, model: str, parallel: int, max_requests: int) -> list[dict[str, Any]]:
    import httpx

    meter, gate_ = Meter(max_requests), asyncio.Semaphore(parallel)
    async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=10.0)) as client:
        async def one(case: dict[str, Any], n: int) -> dict[str, Any]:
            async with gate_:
                try:
                    out = await one_call(case, businesses[case["business"]], key=key, model=model, meter=meter, client=client)
                except Exception as err:  # noqa: BLE001 - one broken call never hides the others
                    out = {"id": case["id"], "opening": "", "turns": [], "error": f"{err.__class__.__name__}: {str(err)[:200]}"}
                print(f"  {case['id']} #{n}{' ERROR ' + out['error'] if out['error'] else ''}", file=sys.stderr, flush=True)
                return {**out, "repeat": n}

        return list(await asyncio.gather(*(asyncio.create_task(one(case, n)) for n in range(1, repeats + 1) for case in cases)))


def main() -> int:
    ap = argparse.ArgumentParser(description="Used by phone_exam.py; prints nothing about the answers.")
    ap.add_argument("--code", required=True)
    ap.add_argument("--cases", required=True, help="the prepared cases (phone_exam.py writes them)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--parallel", type=int, default=6)
    ap.add_argument("--max-requests", type=int, default=0)
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    sys.path.insert(0, str(Path(args.code).resolve()))
    key = None if args.dry_run else os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key and not args.dry_run:
        print("ANTHROPIC_API_KEY is not set", file=sys.stderr)
        return 2
    doc = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    rows = asyncio.run(all_calls(doc["cases"], doc["businesses"], repeats=args.repeats, key=key, model=args.model, parallel=args.parallel, max_requests=args.max_requests or 10**9))
    Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
