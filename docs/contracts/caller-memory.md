# Remember callers (C1 -> C2), 27 Dec 2026

`CALLER_MEMORY` (api, off by default), migration `20261231998854_caller_memory.sql` (after `20261231998853`). Off: nothing is asked and the assistant's instructions are byte for byte those of before.
**Turn it on only after the public privacy text says so** (the sentences are at the end).

## What it does
At the start of an **incoming** call the caller's number is compared with the shop's saved contacts. If it belongs to exactly **one** person (two contacts with different names: nobody), the assistant gets, as background, only what stands in this list:
| Told | How |
|---|---|
| of the last three calls or WhatsApp chats of the last 90 days: the day, and call or chat | nothing else. **What it was about is not told**, not even the name of a product (planner, 27 Dec: "HIV test" can be a product). "The same saree as last time": the assistant asks which one |
| the name | only when the person said it themselves on a call, or when every word is a common Indian name (`person_names.py`). "Ravi Fraud", "Ravi sugar patient": no name. It is said as the shop writes it: heard as "Suneeta", put right to "Sunitha", said "Sunitha" (27 Dec 2026) |
| up to three visits still to come, up to two open orders or quotes as a fixed word | only from the moment the **caller** speaks of their own coming, visit, booking or order ("my", "I"). Not for "what time do you close today?", and never as an opening |

**No sentence that anybody wrote or said reaches the assistant**: no summary, no corrected summary, no "what they want", no note, no purpose of a visit, no product, no amount. They do not leave the database.

**Who is speaking.** The notes are used only while nothing speaks against it. A word for a relative, friend or employer, he/she/they, "wrong number", "this number is mine now", a new SIM, "madam asked me to call", any other person's name in any letters, "not Lakshmi", "Lakshmi is out", or a no to "Lakshmi, right?" takes them out before that very answer, for the rest of the call. Turns that were answered by fixed words are looked at too. This is wide on purpose: "sarees for my sister" also takes them out, and the call is then a normal call.
Without a saved name: calls on which a name was said are not told, and any name takes the notes out unless it is the one said earlier.

A visit that stands and was only spoken of on the call is not booked a second time.

**Nothing waits.** The greeting is spoken without the notes; the first answer has them, or the next one if the read is late. One read, nothing is stored. The log has one line with counts and a code (`off`, `nobody`, or the class of an error).

An erased contact, "Not a customer" (it erases) and an archived contact have no memory. Retention is unchanged.

## The shop's switch: "Remember callers"
`GET /v1/tenants/{tenant_id}/calls/caller-memory` (Owner, Admin; others 403)
```json
{ "available": true, "enabled": true, "updated_at": null }
```
`PUT` the same address (Owner, Admin; no second factor), body `{ "enabled": false }`, same answer. It holds from the next call; every change is in the audit log (`phone.caller_memory`).
| Field | Meaning |
|---|---|
| `available` | `false`: this server cannot do it yet. **Hide the switch.** A `PUT` is then `409 caller_memory_unavailable` |
| `enabled` | on or off now |
| `updated_at` | `null`: the shop never chose, `enabled` is the default |

**Default:** on. Off for a school and a preschool (as the older call settings already say: `call-settings.md`, `contact_memory`), and off where the saved call settings say `contact_memory: false`. A choice made here always wins; `contact_memory` itself has no other effect on calls.

Suggested words: "**Remember callers.** When a saved customer calls, your assistant can know their name, their next visit and when they last called or wrote. It never brings up payments or private matters by itself."

## What the assistant can do about a visit
On the phone it cannot move or cancel a visit. It says that it notes the wish and that the team confirms; the call leaves a to-do. The visit itself stays as it is until somebody changes it.

## Practice calls
`tests/evals/phone_exam/caller_memory.json` (34 calls, te hi kn en):
`cd services/ai-api && ANTHROPIC_API_KEY=... .venv/bin/python ../../scripts/phone_exam.py --cases ../../tests/evals/phone_exam/caller_memory.json --out /tmp/memory`. With `--dry-run` it costs nothing.

## The sentences for the public privacy text ("Calls")
With `CALLER_MEMORY`:
> When someone calls your business, we compare their number with the contacts your business has saved. If it belongs to one of them, the assistant can use that person's name, their coming visits, whether an order or a quote is open, and the days of their last calls and chats, but not what those were about. Phones can be shared, so the assistant does not bring up payments or private matters by itself, and stops using this information when the caller says they are someone else. You can switch this off in your settings.

With `CALL_HISTORY_MATCH` (`caller-number.md`), directly after it:
> When the call ends, we file it under that contact, so your business can see it in the person's history. We do not keep the full number for this.
