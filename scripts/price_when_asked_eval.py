"""Does the phone assistant wait with prices and fees until it is asked (owner, 25 Dec 2026)? Typed turns, once each (the first twelve; --only picks others), made-up businesses only: a saree shop, a school, a clinic. The real call instructions, the real model wrapper
and the real price guard, the way "Talk now" runs them; text only, no voice, no database, no workspace.

    cd services/ai-api && ANTHROPIC_API_KEY=... <python> ../../scripts/price_when_asked_eval.py --out answers.json

Reads ANTHROPIC_API_KEY from the environment only and never prints it. Model: LLM_MODEL, else claude-haiku-5-5 (what staging and production use for calls). At most 12 requests, counted in code; no retry. The answers go to --out and the
screen, nowhere else. `--dry-run` asks no model."""

# ruff: noqa: E501
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "ai-api"))
MAX_CALLS = 12
WEEK = {d: {"open": "10:00", "close": "20:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}


def price(name: str, label: str, rupees: int, period: str = "one_time") -> dict[str, Any]:
    return {"name": name, "label": label, "period": period, "paise": rupees * 100}


SHOPS: dict[str, dict[str, Any]] = {
    "saree": {"name": "Test Sarees", "pack": {"notes": "We sell silk, cotton and fancy sarees for weddings and daily wear.", "prices": [price("Kanchi silk saree", "Price", 12500), price("Soft silk saree", "Price", 6500), price("Cotton saree", "Price", 1200), price("Fancy saree", "Price", 2800)]}},
    "school": {"name": "Test School", "pack": {"notes": "A school from class 1 to class 8. Parents may visit the school before admission.", "prices": [price("Class 5", "Yearly fee", 32000, "per_year"), price("Class 6", "Yearly fee", 35000, "per_year")]}},
    "clinic": {"name": "Test Clinic", "pack": {"notes": "A general doctor and a skin doctor see patients on all working days.", "prices": [price("Doctor consultation", "Fee", 400), price("Skin doctor consultation", "Fee", 700)]}},
}
# business, language, what the caller says, the amount the reply must hold (None: no amount at all)
TURNS: list[tuple[str, str, str, int | None]] = [
    ("saree", "te", "నాకు పట్టు చీరలు కావాలి.", None),
    ("saree", "te", "కాటన్ చీర ధర ఎంత?", 1200),
    ("saree", "kn", "ನನಗೆ ರೇಷ್ಮೆ ಸೀರೆ ಬೇಕು.", None),
    ("saree", "kn", "ಕಂಚಿ ರೇಷ್ಮೆ ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು?", 12500),
    ("saree", "hi", "मुझे शादी के लिए साड़ी चाहिए।", None),
    ("saree", "en", "I need a saree, my budget is three thousand rupees.", 2800),
    ("school", "en", "I want admission for class 5.", None),
    ("school", "en", "What is the fee for class 5?", 32000),
    ("school", "te", "మా బాబుకి ఐదో తరగతిలో అడ్మిషన్ కావాలి.", None),
    ("school", "hi", "कक्षा आठ की फीस कितनी है?", None),   # not on file: says so
    ("clinic", "kn", "ನನಗೆ ಡಾಕ್ಟರ್ ಹತ್ತಿರ ತೋರಿಸಬೇಕು.", None),
    ("clinic", "hi", "डॉक्टर की कंसल्टेशन फीस कितनी है?", 400),
]
# three more, asked with --only 12,13,14: an employee that may not state prices, an owner who tells no fees on the phone, and a follow-up to a price question
TURNS += [
    ("clinic", "hi", "डॉक्टर की कंसल्टेशन फीस कितनी है?", None),
    ("school", "en", "What is the fee for class 5?", None),
    ("saree", "en", "And soft silk?", 6500),
]
EMPLOYEE = {12: {"name": "Asha", "role_code": "receptionist", "responsibilities": ["enquiry_reply", "channel_phone"], "autonomy": {"may_answer_prices": False}}}
NOTE = {13: "Never tell fees on the phone, invite them to visit the school."}
BEFORE = {14: [{"role": "user", "content": "How much is a Kanchi silk saree?"}, {"role": "assistant", "content": "A Kanchi silk saree is Rs 12,500. What occasion is it for?"}]}


class Counted:
    """The model, for MAX_CALLS requests and not one more."""

    def __init__(self, inner: Any) -> None:
        self.inner, self.calls, self.system = inner, 0, ""

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        if self.calls >= MAX_CALLS:
            raise RuntimeError("the limit of 12 requests is reached")
        self.calls += 1
        self.system = system
        if self.inner is None:
            yield "Yes, a cotton saree is Rs 1,200."
            return
        async for piece in self.inner.stream(system, messages, model):
            yield piece


async def run(model: str, key: str | None, only: list[int]) -> list[dict[str, Any]]:
    from app.conversation import providers
    from app.employees import apply as employees
    from app.talk_training import follow_up as follow_up_mod
    from app.talk_training.defaults import defaults_for
    from app.talk_training.routes import _as_a_call_would_say
    from app.telephony import fact_pack, persona, shop_hours
    from app.telephony.phone_llm import PhoneLlm

    inner = Counted(providers.AnthropicStream(key, max_tokens=providers.REPLY_MAX_TOKENS) if key else None)
    out: list[dict[str, Any]] = []
    for i in only:
        kind, language, said, wanted = TURNS[i]
        shop = SHOPS[kind]
        raw = {"hours": {"weekly": WEEK, "closed_dates": []}, "faqs": [], **shop["pack"]}
        pack = fact_pack.build({**raw, "notes": f"{NOTE[i]} {raw['notes']}"} if i in NOTE else raw)
        employee = employees.block(EMPLOYEE.get(i))
        if not employees.may_say_prices(employee):   # as a call does (app/telephony/inbound_routes.phone_parts)
            pack = fact_pack.without_prices(pack)
        training = defaults_for(None)
        follow_up = follow_up_mod.effective(training.model_dump(mode="json"), None, "answer_calls")
        system = persona.system_prompt(business=shop["name"], assistant=persona.DEFAULT_ASSISTANT, language=language, purpose="inbound", facts=shop_hours.facts_for(pack, language), customer_first_name=None,
                                       training=training.model_dump(mode="json"), follow_up=follow_up, allow_prices=pack.has_prices, employee=employee)
        if (persona.PRICE_WHEN_ASKED in system) is not employees.may_say_prices(employee):
            raise RuntimeError("the rule is in the wrong instructions")
        llm = PhoneLlm(inner, shop["name"], lambda language=language: language)
        llm.number_from = "hidden"
        try:
            model_said = "".join([p async for p in llm.stream(system, [*BEFORE.get(i, []), {"role": "user", "content": said}], model)]).strip()
        except Exception as exc:  # noqa: BLE001 - reported by its class only; no second request
            out.append({"business": kind, "language": language, "caller": said, "error": exc.__class__.__name__})
            continue
        spoken = _as_a_call_would_say(model_said, language, training, pack, follow_up, said, shop["name"], no_prices=not employees.may_say_prices(employee))
        amounts = sorted({a for a in fact_pack.all_amounts_paise(spoken) if a})
        ok = not amounts and not any(fact_pack.all_amounts_paise(model_said)) if wanted is None else wanted * 100 in amounts
        out.append({"business": kind, "language": language, "caller": said, "model": model_said, "heard": spoken, "amounts_paise": amounts, "wanted_rupees": wanted, "as_wanted": ok})
    print(f"requests: {inner.calls}, tokens in {getattr(inner.inner, 'input_tokens', 0)}, out {getattr(inner.inner, 'output_tokens', 0)}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default=",".join(str(i) for i in range(MAX_CALLS)), help="the turns to ask, by index from 0, each once: 0,2,4,6,8,10 are those that do not ask for a price")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    key = None if args.dry_run else os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key and not args.dry_run:
        print("ANTHROPIC_API_KEY is not set", file=sys.stderr)
        return 2
    rows = asyncio.run(run(os.environ.get("LLM_MODEL", "").strip() or "claude-haiku-5-5", key, sorted({int(i) for i in args.only.split(",")})))
    for r in rows:
        heard = " ".join(str(r.get("heard") or r.get("error") or "").split())
        print(f"{'ok ' if r.get('as_wanted') else 'NO '} {r['business']} {r['language']} | {r['caller']} -> {heard}")
    Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
