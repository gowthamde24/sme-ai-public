# Recurring reminders: the API contract (9 Dec 2026; C1 -> C2)

A workspace of any business type can set a reminder that **repeats**: monthly rent or a fee due on day N, a yearly renewal on a date, a check-up every six months, a weekly class. It goes to a list of the business's own customers, as a WhatsApp message (an approved reminder template) or as a **call task** on the call list. It is **not a new engine**: each due date becomes one ordinary reminder campaign (the machinery of `campaigns.md`: list, steps, runner, outbox, call list), made by the worker shortly before the date. **Off by default** behind `RECURRING_REMINDERS` (every route below answers `404 not_found` while it is off; the worker makes nothing).

Base `/v1/tenants/{tenant_id}`. Errors have the one shape `{error:{code,message,retry_after,request_id}}` (`reason` is an extra of `reminder_not_ready`). Modules: `campaigns` (and `call_list` for a call task), which every business type has. Database: migration `20261231997911` (table `recurring_reminders`, six functions).

## 1. Who may do what
| Call | Owner | Admin | Sales | Viewer |
|---|---|---|---|---|
| `POST /recurring-reminders` (create) | **yes, with a second factor** | no (403) | no (403) | no (403) |
| `POST .../{id}/pause`, `POST .../{id}/resume`, `DELETE /recurring-reminders/{id}` | yes | yes | no (403) | no (403) |
| `GET /recurring-reminders`, `GET /recurring-reminders/{id}` | yes | yes | yes | no (403) |

**Creating is Owner only, with a second factor** (`403 mfa_required` without it), because a recurring reminder is a standing approval: every due date's campaign is made already approved, which only the Owner may do for a campaign (`campaigns.md`). Pausing, resuming and deleting match the campaign's own pause, resume and cancel (Owner or Admin). Another workspace's id is a 404 like every other route. Each route is one database function that proves the role first. The assistant gets these as tools like every other route (`docs/assistant-tools-coverage.md`): **creating one is a sensitive (sending) tool**, so the assistant asks the person before it makes a reminder that will message customers; deleting is a sensitive (deleting) tool.

## 2. The reminder
```json
{ "id": "uuid", "name": "Monthly rent", "channel": "whatsapp|call", "language": "en|te|hi|kn|ta|ml|mr",
  "wa_template_id": "uuid|null", "message_text": "Hello {{name}}, your rent is due on {{due_date}}.",
  "repeat": { "unit": "week|month|year", "every": 1, "anchor_date": "2027-01-05" },
  "steps": [ { "offset_days": -3, "time": "10:00" }, { "offset_days": 0, "time": "10:00" } ],
  "status": "active|paused|deleted", "contacts_count": 12,
  "next_due": "2027-01-05|null", "last_due_date": "2026-12-05|null", "occurrences": 4, "last_campaign_id": "uuid|null",
  "created_by": "uuid", "created_at": "ts", "updated_at": "ts", "paused_at": "ts|null", "deleted_at": "ts|null" }
```
* **How it repeats**: every `every` weeks, months or years, counted from `anchor_date` (the first due date; it may be in the past). A month or a year keeps the anchor's **day of the month**; on a shorter month it falls on the last day (31 Jan, 28 Feb, 31 Mar; 29 Feb falls on 28 Feb in a common year). `every` is 1 to 24, so "6-monthly" is `{unit: month, every: 6}`.
* **Steps** are offsets from each due date (`-60` to `30` days) with a time of day (India time): 1 to 3 for a WhatsApp reminder ("3 days before and on the day"), exactly 1 for a call task (the day and time the call appears on the call list). A WhatsApp step may not be inside the business's quiet hours (the same rule as campaigns).
* **`next_due`** is the next due date not yet made into a campaign; it is `null` once deleted. `occurrences` counts the due dates made into campaigns; `last_campaign_id` is the campaign of the last one (read it with the Campaigns routes).
* No phone number, no customer's message and no amount is in any answer.

## 3. Create: `POST /recurring-reminders` (Owner, with a second factor)
```json
{ "id": "uuid (optional)", "name": "Monthly rent", "channel": "whatsapp", "language": "en", "wa_template_id": "uuid",
  "message_text": "Hello {{name}}, your rent for {{reference}} is due on {{due_date}}.",
  "repeat": { "unit": "month", "every": 1, "anchor_date": "2027-01-05" },
  "steps": [ { "offset_days": -3, "time": "10:00" }, { "offset_days": 0, "time": "10:00" } ],
  "contacts": [ { "contact_id": "uuid", "reference": "Flat 3B" } ] }
```
-> `201 {reminder, created: true}`. The caller's `id` makes a retry safe: the same id with the same words is `200 {reminder, created: false}`; the same id with other words is a `409` conflict. Without `id` the server makes one.
* `contacts`: 1 to 500 customers of this business (each a contact that is not erased, listed once); `reference` (optional, letters, digits and `/ . _ -`, up to 40 characters) fills `{{reference}}` for that customer (a flat, a class, a plan).
* `message_text`: 8 to 600 characters, one line, merge fields `{{name}}`, `{{due_date}}`, `{{reference}}`, `{{business}}` only. **A repeating reminder carries no amount and no money, promise or complaint word, and no link** (the same text check as every campaign that is not about money): a reminder that names an amount is a payment-due or fee-due campaign with its own approval by the Owner with a second factor. If the text uses `{{reference}}`, every customer needs one.
* `wa_template_id` (WhatsApp): an **approved** template of purpose `reminder` in the same language (`GET /whatsapp/templates`); ignored for a call task.
* The author (an Owner) is the approver of the campaigns the reminder makes (`campaigns.approved_by`). **If the author is no longer an Owner of the workspace** (left, or no longer an Owner), the worker pauses the reminder the next time it is due and makes nothing; an Owner resumes it (`POST .../{id}/resume`) and becomes its approver from then on; an Admin's resume is refused (403) while the approver is gone.

**Refusals.** `422 validation_error` for a shape the request model refuses. `422 reminder_not_ready` with a closed `reason` when the content is not allowed, each with its fixed sentence:

| `reason` | Meaning |
|---|---|
| `no_template`, `template_not_approved`, `template_language`, `template_purpose` | the WhatsApp template is missing, not approved, in another language, or not a reminder template |
| `bad_field`, `link_not_allowed`, `line_break` | a field that does not exist, a link, or more than one line |
| `amount_not_allowed`, `text_words` | an amount, or a money, promise or complaint word |
| `step_in_quiet_hours` | a WhatsApp step falls inside the quiet hours |
| `contact_missing_reference` | the text uses `{{reference}}` and a customer has none |

`409 reminder_state` when the reminder is deleted and the move is not allowed. A module the business does not have is `module_off`; a list that names a customer who is not this business's, or an erased one, is `422 validation_error`.

## 4. Read
* `GET /recurring-reminders?status=active|paused|deleted&after=&limit=1..100` -> `{items: [reminder], next_cursor}`, newest first; **deleted ones only with `status=deleted`**.
* `GET /recurring-reminders/{id}` -> the reminder plus `upcoming: ["2027-01-05", "2027-02-05", "2027-03-05"]` (the next three due dates; `[]` once deleted) and `contacts: [{contact_id, reference, name}]` (`name` is null for a customer who was erased).

## 5. Pause, resume, delete (Owner, Admin)
`POST /recurring-reminders/{id}/pause`, `POST /recurring-reminders/{id}/resume`, `DELETE /recurring-reminders/{id}` -> `{reminder, campaigns_moved}`.
* A WhatsApp reminder whose words are not its template's words (made before migration `20261231998887`): the worker pauses it the next time it is due and makes nothing; resuming answers `text_not_template`.
* **Pause** stops new due dates being made and pauses the open campaigns of the last twelve due dates. **Resume** carries on from the first due date that still has a step to send (**dates that went by while it was paused are not made up**); a step more than a day late is skipped, never sent in a burst. **Delete** is final: the list is emptied, the open campaigns are cancelled and nothing more is made; the row stays (marked `deleted`) for the record. A repeat of the move the reminder is already in answers it as it is (`campaigns_moved: 0`); any other move on a deleted reminder is `409 reminder_state`.

## 6. What the worker does (no API)
Once a tick, only while `RECURRING_REMINDERS` is on, **for a business whose two sending switches are both on** (the global outbox switch and the business's automatic sending) and whose modules are on:
1. For every active reminder whose next due date has its **first step today or earlier** (India date), make that due date's campaign: kind `event`, status `approved` (by the author), its list the reminder's customers who are still there and not erased, its steps planned from the due date (a step more than a day old is recorded as skipped `missed`). The campaign's id is **derived from the reminder's id and the due date**, so a retry, a second worker or a second tick can never make it twice (`exists`: the reminder only moves on).
2. A due date whose last step is already more than a day old is **skipped**, not sent late. A reminder that fell behind catches up at most three due dates a pass. Nobody on the list to remind: the due date is skipped.
3. **WhatsApp**: the existing campaign runner sends each step at its time as an ordinary outbox message (category `campaign_reminder`). **Call task**: each customer who can still be called (a number, not stopped, not erased, phone consent not withdrawn) gets an approved call request and an item on the **call list** (`GET /call-list`), sorted by the step's time; staff place the call through the bridge, which checks the calling hours and the contact again, and record the outcome on the item (the call list's own outcomes).
4. Nothing here is a bypass. **Per message the outbox still applies consent (WhatsApp opt-in), STOP, the suppression key, quiet hours, the daily limit, the global kill switch and the business's automatic-sending switch**; a blocked message is recorded as blocked with its reason, as for any campaign. The campaign is the existing kind `event` so the Campaigns screens and contracts keep their closed list of kinds: the due dates show there as "Monthly rent - 05 Jan 2027".

## 7. Audit and erasure
Each create, pause, resume, delete and each due date made is an audit event (counts and ids, never the words). `name` and `message_text` are the owner's words (PII class): erased by the tenant scope and swept; deleting a reminder empties its list. The customers' ids are the business's own contact ids; an erased customer is skipped when a due date is made.

## 8. Not here
Editing a reminder (delete it and make a new one), amounts and ledger-based reminders (use the payment-due and fee-due campaigns), a screen for the reminders (C2), and real sending (the same switches and approvals as every campaign).
