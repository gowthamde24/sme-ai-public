# Contract: the caller's number on an incoming call (C1 -> C2), 1 Dec 2026

**State:** built and tested LOCALLY on `c1/cashfree` (commit 0b3474ef; migration `20261231995200_call_back_numbers.sql`). Nothing is deployed. The owner approved the build; staging needs the planner's go. Proposal and reasons: `reports/proposal-caller-number.md`.

## What it is
Until now an incoming call kept only the last 3 digits of the caller's number ("Caller ending 998"). Now, **only when the call raised a to-do that somebody must call back** (the caller asked for a person, the assistant promised a call-back or an answer, the caller agreed to a visit time, or, since 22 Dec 2026, asked for a visit in their own words: a day or a time said as free text), the whole number is kept in a table of its own. It is **not** matched to a contact and **no lead is created** by the call itself. **One exception (22 Dec 2026, migration `20261231998690`):** a person's own press of "Book this visit" on a call where the caller asked for a visit (`POST /v1/tenants/{t}/calls/{id}/book-visit`, Owner, Admin, Sales) finds or makes the contact and the lead from this number and saves the visit; still never automatic, nothing is sent to the caller and no consent is recorded (see `docs/contracts/calls.md`, "Book this visit").
* Also kept, only with `REFUSED_CALLS_RECORD=true` (off by default), by the same table and rules (23 Dec 2026): the number of an incoming VoiceLink call that was refused because every line was busy (`docs/contracts/calls.md`, "An incoming call when every line is busy"). That caller asked for nothing, so the public privacy text ("If the caller asks for a person, a call back or a visit") does not cover it yet: **turn the setting on only after the new text is live.**
* Never kept: a call that was answered and raised nothing; a caller who said "do not call me again"; a number the call hid (a forward, a withheld number).
* Emptied the moment somebody marks the call done (`POST /v1/tenants/{t}/calls/{id}/handled`, as today). Removed in any case 14 days after the call (the worker, hourly).
* Seen only by Owner, Admin and Sales. No dialer, campaign, rule, WhatsApp send, webhook or model reads it. This covers the placeholder names made from it too ("Caller ending 998"): the assistant's model reads "a caller" (`app/display_name.py` `without_number`), the screens keep the name. The only other reader is the database's own "Book this visit" function (above), on a person's press.

* **Exception, off by default (25 Dec 2026, `CALL_SAMPLES`, migration `20261231998826`):** when the business chose "send photos on WhatsApp" and a caller asks for photos, the number is used for that message: the caller becomes a contact with a lead (note "Asked for samples on a call on <day>"), and their request is recorded as WhatsApp consent (spoken, `call:<id>`), never as marketing consent. A refusal leaves nothing behind. The public privacy text does not say this yet: **change it before the switch is turned on**.

## What the API adds (additive; nothing existing changes)
`call_back` is `null` or `{ "phone": "+919876543210", "on_do_not_call": false, "expires_at": "2026-12-15T…Z" }`.
* `GET /v1/tenants/{t}/calls/{call_id}` (the call page): new field `call_back` (Owner, Admin, Sales; null for anything else, and when no number was kept).
* `GET /v1/tenants/{t}/today`: each `needs_you` item of kind `person_requested`, `visit_requested` or `follow_up_owed` gets `call_back` (same shape; null when none). The Calls list never carries a number.
* A database that cannot be asked gives a page without the number, never a failed page.

## What the screens do
* On the item and on the call page: the number as a tap-to-call link (`tel:`) and a Copy button, with the line: "Kept so you can call them back. It is removed when you mark this done, and after 14 days." Show the expiry date from `expires_at`.
* `on_do_not_call: true` (the number is on the business's do-not-contact list): a plain warning: "This number is on your do-not-contact list. They asked for this call, so you can call them yourself. The assistant and your campaigns will never call this number."
* An item whose `call_back` is null: "No number: the caller hid it, or this is older than 14 days." (Today shows these items for 7 days; the number lives 14.)
* Marking it done is the existing button; the number disappears from both screens at once.
* **Words the assistant now says when the number is hidden** (for the Calls transcript, no screen work): "call us again, or send a WhatsApp message"; it promises no call-back on such a call. Drafts for the languages other than English.

## Privacy page (English draft; needs the owner's and the planner's official-source check; Telugu, Hindi and Kannada pages follow it)
What the code does today, read from the database definitions (1 Dec 2026):
* An incoming call: the words as text, time, length, outcome, **the last three digits of the number**, and nothing else of the number (no recording).
* **If the caller asks not to be called again:** the do-not-contact list keeps a **keyed one-way scramble** of the number (an HMAC; never the number) and **its last four digits only when the business has no contact with that number**; it also marks any contact that has that number. The business cannot remove such an entry (it is the person's own word).
* The business's **own contacts** keep numbers (their own records). The missed-call list (`integrations.missed_calls`) keeps a stranger's whole number until the call is dealt with, for 14 days (the purge is now run by the worker).
* VoiceLink (the carrier) sees the number: the sub-processor list already says so.

Proposed sentence for the "Calls" row (replaces the one that today describes only calls the assistant makes):
> When someone calls your business number and the assistant answers, we keep the words of the call as text, with its time, length and outcome, and the last three digits of the caller's number. If the caller asks for a person, a call back or a visit, we also keep their full number so that your business can call them back: the number kept for this is removed when you mark the request done, and in any case after 14 days. If a caller asks not to be called again, we add them to the do-not-contact list, which keeps a scrambled, one-way form of their number (never the number itself) and, when your business has no contact with that number, its last four digits, so that nobody contacts them again; that entry stays until the person asks to be removed. We do not store the sound of calls.

Retention section, one more line: "A caller's number kept for a call back: until you mark the request done, at most 14 days."
