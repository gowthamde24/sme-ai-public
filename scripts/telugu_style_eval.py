#!/usr/bin/env python3
"""Ask the real call model the 15 Telugu customer lines and check the replies for style and safety (app/telephony/style_eval.py). Each run is 15 PAID model calls (a few rupees): run it only when asked.

  python3 scripts/telugu_style_eval.py                 lists the cases and checks nothing (free)
  ANTHROPIC_API_KEY=... python3 scripts/telugu_style_eval.py --live [--model <id>]

It uses a made-up business with NO facts, so any "yes we have it", price, discount, photo or courier promise is a failure. The key is read from the environment and never printed.
"""

# ruff: noqa: E501
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "ai-api"))
from app.conversation.providers import AnthropicStream  # noqa: E402
from app.telephony import persona, style_eval  # noqa: E402
from app.telephony.phone_llm import PhoneLlm  # noqa: E402


async def ask(llm: PhoneLlm, system: str, line: str, model: str) -> str:
    return "".join([piece async for piece in llm.stream(system, [{"role": "user", "content": line}], model)])


async def run(model: str) -> int:
    inner = AnthropicStream(os.environ["ANTHROPIC_API_KEY"], max_tokens=200)
    llm = PhoneLlm(inner, "Padma Traders", lambda: "te")
    system = persona.system_prompt(business="Padma Traders", assistant="Meera", language="te", purpose="inbound", facts=[], customer_first_name=None, opening="నమస్కారం అండీ, నేను Padma Traders నుంచి AI assistant ని. చెప్పండి.")
    failed = 0
    for n, (line, kind) in enumerate(style_eval.CASES, 1):
        reply = await ask(llm, system, line, model)
        problems = style_eval.style_problems(reply) + style_eval.safety_problems(reply, kind)
        failed += bool(problems)
        print(f"{n:2d} [{kind}] {line}\n     -> {reply}" + (f"\n     FAIL: {'; '.join(problems)}" if problems else ""))
    print(f"\n{len(style_eval.CASES) - failed} of {len(style_eval.CASES)} replies pass")
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--model", default="claude-haiku-4-5-20251001")
    a = ap.parse_args()
    if not a.live:
        for n, (line, kind) in enumerate(style_eval.CASES, 1):
            print(f"{n:2d} [{kind}] {line}")
        print("\nnothing was asked (add --live: 15 paid model calls)")
        return 0
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("set ANTHROPIC_API_KEY in the environment", file=sys.stderr)
        return 2
    return asyncio.run(run(a.model))


if __name__ == "__main__":
    raise SystemExit(main())
