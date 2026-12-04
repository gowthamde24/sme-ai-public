# "What it may do on its own": the API contract (C1 -> C2; 3 Dec 2026)

Status: **built and tested locally** (migration `20261231996700_assistant_autonomy.sql`, pgTAP 327 with 26 checks, `tests/test_assistant_autonomy.py` with 9, real SQL json in `tests/fixtures/autonomy_real_json.json`). Not on staging yet. Base `/v1/tenants/{tenant_id}`.

## 1. What it is (plain words for the screen)
Three plain choices over TWO stored settings:
| level | words for the Owner | A: automatic WhatsApp replies | B: the assistant books a visit by itself |
|---|---|---|---|
| `ask_all` | Ask me about everything | off | off |
| `routine` | Handle the routine, ask me before booking a visit | on | off (a visit waits for the Owner's OK) |
| `routine_and_visits` | Handle the routine and book visits too | on | on |

- **B governs visit booking on WhatsApp AND on calls**, not only calls. (`assistant_settings.may_book_visits`; every reader goes through `app.appointment_assistant_may`: WhatsApp offer slots / book a chosen slot / cancel for the customer, and the phone booking.) The older word `call_visits` in `GET /limits` is the same setting: do not label it "on a call".
- **WhatsApp booking also needs A on**: the booking flow runs inside the automatic-reply worker. So with A off, B only matters on calls.
- Reading the customer's next appointment and listing the slots a call may offer are not gated by B.
- Nothing else is touched: the other "may do" settings (prices, media, dues, discount, big orders, call hours) and the automatic-sending switch of the outbox stay as they are.

## 2. `GET /assistant/autonomy` (any member)
```json
{ "level": "ask_all" | "routine" | "routine_and_visits" | "custom", "auto_reply": true, "book_visits": false, "saved": true }
```
- `level` is **derived, and only when the two stored settings match exactly one row of the table above.** Any other state is `"custom"` (for example A off with B on: visits are booked on calls without automatic replies). **For `custom` show both raw values (`auto_reply`, `book_visits`) and never a sentence that says "nothing goes out without your OK".** The Owner picks a level to get out of `custom`.
- `saved: false` = the AI assistant's settings were never saved (`book_visits` is then `false`, `level` is `ask_all` while A is off).
- Another business's workspace: 404.

## 3. `PUT /assistant/autonomy` (Owner + second factor)
Body `{ "level": "ask_all" | "routine" | "routine_and_visits" }`, nothing else (422 otherwise). Answer: the same object as GET (the new state).
- Both settings are written in **one transaction**, **loosening and tightening alike** (this is the only place that can turn B back on; `PUT /limits` only tightens).
- **One audit entry** `assistant.autonomy_changed` (old and new level, `auto_reply`, `book_visits`). The same level again changes and audits nothing and answers 200.
- Errors: 403 (not the Owner), 401 / second factor missing, 422 (unknown level or key), `409 not_saved` (the AI assistant's settings were never saved: save them first; nothing is written).

## 4. Notes for the page
- After a PUT the limits screen (`GET /limits`) shows `call_visits` = `alone` exactly when `book_visits` is true.
- Do not offer "Ask me about everything" as selected while `level` is `custom`.
- Not decided here: whether a workspace type (for example education) should never get `routine_and_visits`.
