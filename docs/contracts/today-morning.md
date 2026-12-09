# Today, the morning page: the API contract (C1 -> C2, 9 Dec 2026)

`GET /v1/tenants/{tenant_id}/today/morning` (any member of the workspace), also available as the opt-in section `morning` of `GET /today/summary?include=morning`. One read: the day's numbers with yesterday's, what waits for the owner, what is coming up, each helper's line, a heads-up strip, the set-up steps. It writes nothing. The database function is `public.today_morning` (migration 20261231997899, pgTAP 357); the rest is shaped in `app/today/morning.py`.

Everything is a real row or a closed word. A value the data does not have is `null`, an empty list or absent; nothing is estimated. Texts are NOT sentences: the screen words every key in its own language (en, te, hi, kn).

```json
{ "date": "2026-12-09",                       // the India day
  "business_name": "…",
  "status": { "state": "on" | "paused" | "setup", "needs_you": 3,
              "blockers": [ { "key": "no_team_member" | "team_paused" | "needs_phone_number" | "whatsapp_not_connected" | "sending_stopped", "ref": "ai_team" | "phone_numbers" | "whatsapp" | null } ] },
  "needs_you": { "total": 3, "items": [ <the same item as GET /today needs_you; at most 5, in Today's order> ] },
  "numbers": { "calls_answered": {"today": 4, "yesterday": 6}, "calls_missed": {…}, "new_enquiries": {…}, "visits_booked": {…}, "whatsapp_sent": {…}, "whatsapp_waiting": 2 },
  "coming_up": [ { "at": "2026-12-09T10:30:00+05:30", "kind": "visit" | "callback" | "followup", "who": "Ramesh K" | null, "ref": {"type": "lead" | "call", "id": "uuid"} } ],
  "team": [ { "helper": "caller", "state": "busy" | "due" | "waiting" | "idle" | null, "did_today": 7, "next_run_at": "ISO" | null } ],
  "heads_up": [ { "kind": "credits_low" | "tool_disconnected" | "template_needs_change" | "quiet_hours", "target_type": "billing" | …, "target_id": "uuid" | null } ],
  "get_started": { "steps": [ { "key": "connect_tools" | "add_member" | "add_products" | "test_call", "done": false } ] } | null,
  "credits": { "balance": 120 } | null }
```
## Meaning, field by field
- **`status.state`:** `setup` when the workspace has no AI team member (draft, on or paused), `paused` when it has members but none is on, else `on`. **`blockers`** are always present (empty when nothing is missing); the screen shows each as a button that opens the page named in `ref` (`ai_team`, `phone_numbers`, `whatsapp`; `null` = only Stack19 can end it: sending is switched off platform-wide). `needs_phone_number`: no number registered; `whatsapp_not_connected`: no active WhatsApp account; `sending_stopped`: a WhatsApp account is connected but sending is off.
- **`numbers`:** India days (`today` from 00:00 IST, `yesterday` the day before). `calls_answered` incoming calls the assistant answered; `calls_missed` incoming calls that ended unanswered; `new_enquiries` first-time lead arrivals (any source); `visits_booked` visits made that day and not cancelled; `whatsapp_sent` messages sent that day; `whatsapp_waiting` WhatsApp messages waiting for approval right now (not per day).
- **`coming_up`:** Owner, Admin and Sales only (empty for a Viewer). Today's booked or confirmed visits, callbacks a caller asked for that are not handled yet, and follow-ups scheduled for today; at most 20, in time order. `who` is the contact's name as stored; no phone number or e-mail is returned.
- **`team`:** Owner, Admin and Sales only (empty for a Viewer, and when the AI team read fails: the page still comes). One line per helper of the AI team's day (`GET /ai-team/day`): `state` is its `status_now.kind`, `did_today` its count for today, `next_run_at` the next due time when it has things due.
- **`heads_up`:** only what is true now, one of each kind, in the order they were met: `credits_low` (a top-up or line-renewal item is waiting), `tool_disconnected` (a connected CRM or lead source failed), `template_needs_change` (WhatsApp sent a template back), `quiet_hours` (messages are held until morning right now). The item's own target is given so the screen can open it. **Consent waiting is not here yet:** no source for it exists; it will be added when one does.
- **`get_started`:** the four first steps, plus two read from the settings that own them (9 Dec): `opening_hours` (done when the shop's hours were saved, not the defaults) and `handover_rules` (done when at least one hand-over person is set; Owner and Admin only). A step that cannot be read is left out of the list, never guessed. The four first steps: `null` once all are done. `connect_tools` is done by any connected CRM/sheet or an active WhatsApp account; `add_member` by any team member; `add_products` by any catalogue item; `test_call` by any test (sandbox or simulated) call.
- **`credits`:** the wallet's balance in whole credits: 1 credit = Rs 1 (the owner's decision of 9 Dec 2026), so the wallet's paise divided by 100 and rounded DOWN (Rs 123.45 is 123 credits). `null` when billing v2 is off or the wallet cannot be read. Fees stay in rupees; usage is shown in credits by the screens.

## Roles and errors
Any member reads (Viewer too, without `coming_up` and `team`). A person who is not a member of the workspace gets `404`; no session `401`. An answer from the database that cannot be read gives `502 bad_gateway`, never a guess. The page is cheap: one database read (numbers, timeline, facts), the Today read the page already makes, and the AI team's day (cached 15 s per person and day).
