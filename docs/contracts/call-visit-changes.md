# Moving and cancelling a visit on the phone (C1 -> C2), 27 Dec 2026

`CALL_VISIT_CHANGES` (api, off by default), migration `20261231998855_call_visit_changes.sql` (after `20261231998854`). For every kind of business. Off: nothing is asked and calls are as before. It works with `CALLER_MEMORY` off too.

## On the call
The visits still to come of the calling number are known to the assistant. A caller who wants to move or cancel one is asked **one** question that names its day and time (for a move also the new one): "Shall I cancel your visit on Monday at 11 in the morning?".
* **Changed by itself only when all of this holds** (27 Dec 2026, after a review; everything else is a request on Today and the old visit stays):
  1. the assistant asked **our ready sentence** for that visit and that action, with the day and the time, as the last sentence of its turn. In its own words, with "or", "keep", "confirm" or "why": it does not count;
  2. the whole answer is a plain yes ("yes", "అవును", "हाँ", "ಹೌದು", also with "do it", "go ahead", "okay" or "thank you" after it, with "cancel it" for a cancel or "change it" for a move). "Okay", only "cancel it", only "जी" or "ఆ" counts when the same was asked twice. Our question may have its day and time in other words ("11 AM") or start with "no problem"; the day, the time and the action must be the visit's;
  3. after that yes the caller says only thanks, goodbye, "no" to "anything else?", or a question about the price of goods or whether we have them (a fee, parking, the way, how late, how many people: about the visit, so a person asks; "no no" too). Any other line of theirs, and any later line of ours about the visit, leaves it to a person. The newest answer wins;
  4. it is one visit to come, named by day and time.
* **"I'll cancel it"** is said only when the yes has come (the code tells the assistant so). Not settled: "Our team will confirm about your visit on WhatsApp or with a call.", at the latest before the goodbye.
* A plain no changes nothing and is no request.
* **Move:** only to a free time of the coming week, by the same rules as a new visit.
* Another person speaks, or two people share the number: no visit is told and none is changed; the team gets a to-do.
* "Do not call me again" in the same call: both are written, the do-not-call and the wish. With several visits and no word which one, each is a request.
* The change is made when the call is over. The assistant never says that it is done already.
* A new time agreed with somebody who has a visit is always a move. It never becomes a second visit.

| The shop | A clear wish | Everything else (hung up, own words, "I will come" after a yes) |
|---|---|---|
| the assistant may book visits (`may_book_visits`), and hours are saved | moved or cancelled at once; the usual one WhatsApp message "time changed" (`VISIT_CONFIRM_WHATSAPP`) | a request, `clear: false` |
| the shop confirms visits by hand | a request; the old visit stays until a person decides | a request, `clear: false` |

A visit that was only asked for on an earlier call and is not booked yet is replaced: the older call leaves Today, the new wish is on it.

## Today
A new kind `visit_change_requested`, for Owner, Admin and Sales. `summary` is ready to show ("Asha wants to move the visit from Mon 28 Dec, 11:00 to Tue 29 Dec, 16:00."), `id` is the request's id, `target` is `{"type": "phone_call", "id": <the call>}`.

**What to build:** the item with one button, **"Move the visit"** or **"Cancel the visit"**, and a second, quieter one, **"Leave it"**. With "It was not clear on the call" in the summary show the call button first.

## Routes (Owner, Admin, Sales; others 403)
`GET /v1/tenants/{tenant_id}/visit-changes`
```json
{ "items": [ { "id": "...", "visit_id": "...", "call_id": "...", "lead_id": "...", "customer": "Asha", "wish": "move", "status": "open", "clear": true,
  "from_at": "2026-12-28T05:30:00+00:00", "to_at": "2026-12-29T10:30:00+00:00", "created_at": "..." } ] }
```
`open` waits for a person. `done`: the assistant changed it itself; listed for 48 hours or until `seen`. A request disappears when the visit was changed in another way. `to_at` is null for a cancel, or when no time was agreed.

`POST /v1/tenants/{tenant_id}/visit-changes/{id}/decision` with `{ "decision": "accept" | "decline" | "seen" }` -> `{ "id", "status": "accepted" | "declined" | "done", "replayed", "visit": {...} }`
* `accept` moves or cancels by the same rules as Visits: `409` when the time was taken meanwhile or the shop is closed then (the same codes as `POST /visits/{id}/change`), and when the request is over. `accept` of a move without `to_at` is refused as invalid input: open the visit and pick a time.
* Pressing twice changes nothing twice.

## The call's record (`captured`)
`visit_change`: `moved`, `cancelled`, `wants_to_move`, `wants_to_cancel`, `not_changed` (it could not be written: the call is on Today as a follow-up) or `which` (they have several visits and agreed a new time: ask which one it replaces). `visit_before` and `visit_after`: "Mon 28 Dec, 11:00".

## Logs
`visit_change` lines carry counts and closed words only: never a day, a name or a number.
