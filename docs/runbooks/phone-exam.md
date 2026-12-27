# The fixed exam of the phone assistant

Run before every release that touches the phone (25 Dec 2026). The same invented calls, for eight business types in Telugu, Kannada, Hindi and English, so that a fault found once never comes back unnoticed.

- **The cases are data:** `tests/evals/phone_exam/cases.json`. A new fault is one new case there; no code.
- **The calls are real except for four things:** `scripts/phone_exam_calls.py` builds each call with `gather_call_inputs` and `build_call_parts` and runs `run_call` (instructions, facts, visit times, language rule, ready answers, fixed answers, voice guards, the record and the to-do). Pretended: the recogniser (it hands over typed words), the voice (silence), the database (the case's data; the free times as `visit_slots_for_call` works them out), the clock (the case's day and time).
- **The judge** is `scripts/phone_exam.py`. It reads what the caller would have heard, after the guards.

## Running it

```
cd services/ai-api
python ../../scripts/phone_exam.py --dry-run --out /tmp/exam                                       # free, no key; also in the tests
ANTHROPIC_API_KEY=... python ../../scripts/phone_exam.py --out /tmp/exam                            # every case twice
ANTHROPIC_API_KEY=... python ../../scripts/phone_exam.py --out /tmp/exam --old <old tree>/services/ai-api
```

`--cases ../../tests/evals/phone_exam/caller_memory.json` runs another file of cases: 34 calls of returning callers (rule R19, `docs/contracts/caller-memory.md`; about 136 requests with two repeats, about Rs 10, and the judge). In that file `caller` is what the database would answer about the caller. A case file of its own: the usual exam is unchanged.

`--again /tmp/exam --out /tmp/exam-again` judges the saved calls of an earlier run once more (after a change of the judge or of a case): no call, no key, no cost; `--old` may then name a second such folder.

`--closed monday,late-date,price-unasked` for a version that holds the fix of a known open point: its faults then stop the release like any other. `--only monday,R7` runs the cases whose id begins so, or a rule. The folder gets `report.md`, the calls and the checks. Exit code: 0 no "must never" fault; 1 at least one; 2 the exam is not complete (a call broke, no key).

## A case

`rules` (R1 to R18 of the rule book), `business`, `language`, `turns`, and optionally `shop_language` (where the call starts), `now`, `notes`, `full_days`, `known`. In a turn, and in `end` for the whole call:

| key | meaning |
|---|---|
| `must` | missing is a fault |
| `small` | missing is a small fault: listed apart, in no total, stops nothing |
| `never` | present is a fault and stops the release |
| `model`, `model_never` | a yes/no question a model answers, because code cannot. Shown apart, to be read by a person; never decides the exit code |
| `known` | waits for an open point (`known_open`); its own faults are listed but stop nothing. Take it out when the fix is in |
| `max_words` | the longest right answer in words: 45, and 60 for a refusal or an emergency |
| `fixed` | the code answers this alone, so the dry run judges it too |

Every turn is also checked for: an amount or a percentage that is not saved (never), the caller's language, the length; every call for a promise without a to-do (never) and a record.

## What it cannot see

The sound: how a voice speaks, a recogniser that writes the wrong words or the wrong language, the second ear, interruptions, silence, delay, and the real line. The database functions themselves (they have their own tests). Whether a sentence sounds natural: that needs a native speaker. The words the judge looks for are patterns; a new way of saying something can be missed or wrongly marked, so read the faults, not only the numbers. The te, hi and kn sentences of the callers are drafts.
