# One customer in the chat: settings, photos, history, notes (C1 -> C2, 27 Dec 2026)

Migration `20261231998845_customer_chat_settings.sql`. It needs `20261231998844` (the daily limit: null = no limit, and the guard of 100) and refuses to run without it.
Base `/v1/tenants/{tenant_id}`. `lead_id` is the id the chat page already has. Errors have the usual shape `{error: {code, message, ...}}`. Times are ISO 8601 with offset.

## 1. Settings for this customer
They belong to the **person** (the contact), so they hold in every chat with the same contact.

`GET /conversations/{lead_id}/settings` (Owner, Admin, Sales)
```json
{ "lead_id": "<uuid>", "contact_id": "<uuid>",
  "assistant": "usual",
  "daily_limit": { "mode": "usual", "value": null },
  "shop": { "assistant_on": true, "daily_limit": 10 },
  "can_change": true }
```
| Field | Meaning |
|---|---|
| `assistant` | `usual` (as the shop's own setting) or `off` (nothing is answered by itself) |
| `daily_limit.mode` | `usual`, `own` or `none` (no limit) |
| `daily_limit.value` | the number with `own`, else `null` |
| `shop.assistant_on` | whether the shop's automatic replies are on now. It is about the shop's switches only; `auto_reply_available` of the chat still says whether this server can send them |
| `shop.daily_limit` | the shop's number; `null` = the shop has no limit |
| `can_change` | true for Owner and Admin. With false, show the values without controls |

`PATCH /conversations/{lead_id}/settings` (Owner, Admin; others 403). Send only what changes; the answer is the same body as GET.
```json
{ "assistant": "off" }
{ "daily_limit": { "mode": "own", "value": 25 } }
{ "daily_limit": { "mode": "none" } }
```
- `own` needs `value`, a whole number from 1 to 1,000,000. `usual` and `none` take no `value`. An empty body, or anything else: 422.
- An unknown chat, or one of another business: 404 `not_found`.

**What `off` stops:** the automatic reply, the away reply, photos, prices or the address sent on request, photos asked for on a call, and the message after a missed call. An automatic reply that was still waiting to go is stopped too. Drafts that wait for an OK stay, for a person to decide.
**What `off` does not stop:** anything a person writes or approves, visit confirmations and reminders, and phone calls (the assistant still answers the phone).
Everything the customer writes still arrives.

**The two switches.** `POST /conversations/{lead_id}/assistant` (one chat; Owner, Admin, Sales) stays as it is. The assistant answers only when both allow it, so:
- `assistant_enabled` in the chat list and the thread is false when either is off;
- the thread always has `assistant_off_for_customer` (boolean). When true, show the chat's own switch as off and not tappable, and say that it is off for this customer;
- switching the chat's switch on meanwhile answers `{"lead_id", "assistant_enabled": false, "assistant_off_for_customer": true}`.

**The limit** counts as the shop's does. A reply a person types in an open chat is not stopped by it. Above every choice, automatic messages stop at 100 a day for one customer. STOP, consent, quiet hours and the OK for money are unchanged.
Every change is in the audit log (`customer.chat_settings`, the values before and after).

## 2. Photos of one chat
`GET /conversations/{lead_id}/media?limit=<1..100, default 30>&cursor=<next_cursor>` (Owner, Admin, Sales), newest first.
```json
{ "items": [ { "id": "<uuid>", "kind": "photo", "message_id": "<uuid>", "at": "iso", "status": "sent",
               "name": "Green Kanchi silk", "thumb_url": "https://…", "url": "https://…" } ],
  "next_cursor": "<uuid>" }
```
- `status`: `sent`, `queued` or `needs_approval`. Messages that were blocked or failed are left out.
- The addresses are signed and short-lived, as in the thread. Either can be `null` (the photo is gone from the catalogue): draw the tile without a picture.
- `next_cursor` is `null` on the last page. A cursor that is not of this chat: 422 `invalid_cursor`.
- **Only our own photos exist.** What a customer sends (photo, file, voice note) is not stored by Stack19: the thread has a line for it, never the file. No file (PDF) is sent from a chat either. So the page is "Photos you sent", and must not promise the customer's.

## 3. Calls, visits, quotes and orders of this customer
`GET /customers/{lead_id}/timeline?kinds=call,visit,quote,order&limit=20` (docs/contracts/customer-timeline.md). New: `kinds`, a comma list; without it the answer is as before.
**Use `kinds` in the customer panel.** Without it messages fill the pages and push the calls out.
These four kinds are now those of the **person**: of every chat of the same contact, and of a contact with the same number and the same name.
There is no second list for calls and visits; a visit is opened by `target.id`, a call by `target.id`.

## 4. Notes
Nothing new: `GET /leads/{lead_id}` answers `profile.notes`, `PATCH /leads/{lead_id}/profile` with `{"notes": "…"}` saves them (at most 2,000 letters; audited; erased with the person).
