# Contract: the caller's number on an incoming call (C1 -> C2), 1 Dec 2026

**State:** built and tested LOCALLY on `c1/cashfree` (commit 0b3474ef; migration `20261231995200_call_back_numbers.sql`). Nothing is deployed. The owner approved the build; staging needs the planner's go. Proposal and reasons: `reports/proposal-caller-number.md`.

## What it is
Until now an incoming call kept only the last 3 digits of the caller's number ("Caller ending 998"). Now, **only when the call raised a to-do that somebody must call back** (the caller asked for a person, the assistant promised a call-back or an answer, the caller agreed to a visit time, or, since 22 Dec 2026, asked for a visit in their own words: a day or a time said as free text), the whole number is kept in a table of its own. It is **not** matched to a contact and **no lead is created** by the call itself. **One exception (22 Dec 2026, migration `20261231998690`):** a person's own press of "Book this visit" on a call where the caller asked for a visit (`POST /v1/tenants/{t}/calls/{id}/book-visit`, Owner, Admin, Sales) finds or makes the contact and the lead from this number and saves the visit; still never automatic, nothing is sent to the caller and no consent is recorded (see `docs/contracts/calls.md`, "Book this visit").
* Also kept, only with `REFUSED_CALLS_RECORD=true` (off by default), by the same table and rules (23 Dec 2026): the number of an incoming VoiceLink call that was refused because every line was busy (`docs/contracts/calls.md`, "An incoming call when every line is busy"). That caller asked for nothing, so the public privacy text ("If the caller asks for a person, a call back or a visit") does not cover it yet: **turn the setting on only after the new text is live.**
* **Also kept (28 Dec 2026, migration `20261231998861`): the number of a call in which the person perhaps asked not to be called** (`docs/contracts/refusal-to-check.md`), so that no automatic call goes to it until the Owner or an Admin has answered. The same table and the same 14 days. "Done" does not empty it while the question is open; the answer does (unless somebody still has to call back). For our one call back to a person who hung up it is a copy, which ends when the original would have ended. A contact who has the number is written down with the question by id, so for a saved person the question holds without the number.
* Never kept (one exception, off by default: "A caller who hung up" below): a call that was answered and raised nothing; a caller who said "do not call me again"; a number the call hid (a forward, a withheld number).
* Emptied the moment somebody marks the call done (`POST /v1/tenants/{t}/calls/{id}/handled`, as today), except while the question above is open. Removed in any case 14 days after the call (the worker, hourly).
* Seen only by Owner, Admin and Sales. No dialer, campaign, rule, WhatsApp send, webhook or model reads it. This covers the placeholder names made from it too ("Caller ending 998"): the assistant's model reads "a caller" (`app/display_name.py` `without_number`), the screens keep the name. The only other readers are the database's own functions: "Book this visit" (above), on a person's press, and the check that keeps automatic calls **away** from a number with an open question.

* **Exception, off by default (25 Dec 2026, `CALL_SAMPLES`, migration `20261231998826`):** when the business chose "send photos on WhatsApp" and a caller asks for photos, the number is used for that message: the caller becomes a contact with a lead (note "Asked for samples on a call on <day>"), and their request is recorded as WhatsApp consent (spoken, `call:<id>`), never as marketing consent. A refusal leaves nothing behind. The public privacy text does not say this yet: **change it before the switch is turned on**.

## Whose call was it (27 Dec 2026, migration `20261231998852`)
**Off by default, all of it, until the new privacy sentence (below) is approved and live.** The switch is in the database, because the database does the filing: the platform flag `call_history_match`. The operator turns it on with `select app.operator_set_call_history_match(true);`, which also goes once through the numbers kept in the last 14 days and answers how many calls it filed; `(false)` stops new ones.
Switched on: a call whose number is kept is filed under the saved contact with that number, so that the customer's history shows it: when the number is kept, and when a contact with it is made later (the person writes on WhatsApp). The rules, in the database (`app.call_tie`, `app.call_person`):
* only when the number belongs to **one** person. Several contacts with it and different names: the call stays without a person. The same name twice: the older contact.
* no contact, no lead and no consent is made, and nothing else of the call changes. A call of category `do_not_call`, `wrong_number` or `wrong_person`, and a pretend call, is left alone.
* the call then belongs to the person: their erasure erases its words too.
* **a shared phone:** when one person is saved with a number, every call from that phone is filed under them, whoever spoke. The history shows calls from the number, not proof of who called.
* the contact gets another number, or none: the calls filed by the old number are taken out again, also when the person only changed their number; a kept number is looked at again. A tie that a person made ("Book this visit") is never changed.
* "Book this visit" on a call that is still filed under a contact with another number: the contact with the caller's number takes its place.

**A call that raised no to-do: `CALL_HISTORY_MATCH` (the phone server) as well, off by default.** It does nothing while the database's switch is off. On: when the call ends, the phone server asks the database whose number it is (`public.phone_call_match_person`). The number is compared and **not stored**. Off: such a call is in nobody's history. **Turn it on only after the public privacy text says so.** The sentence, for the paragraph "Calls":
> When a call ends, we compare the caller's number with the contacts your business has saved. If it belongs to one of them, we file the call under that contact, so your business can see it in that person's history. We do not keep the full number for this.

## A caller who hung up (25 Dec 2026, `HUNG_UP_CALL_BACK`, off by default; migration `20261231998838`)
The second exception to "a call that raised nothing keeps nothing". On: when nobody could help an incoming caller, their number is kept in the same table for one purpose, that a **person** of the business can call back from their own phone. Nothing in Stack19 dials it, and no screen says that the assistant calls.
* **Which calls** (`app/telephony/call_back_number.py` `not_helped`): the caller hung up within 10 seconds, or hung up before anything they said was answered (`hung_up`); the call broke on our side before that, or every line was busy (`not_through`; with this switch the busy call is written also without `REFUSED_CALLS_RECORD`). Not: a call we ended because nobody spoke, a call refused for another reason (credits used up, number switched off), a call that raised a to-do of its own (that rule above stays).
* **Never kept:** a hidden number; a number on the do-not-contact list; a contact who said stop; a number marked "Not a customer"; a number the do-not-contact list cannot be asked about.
* **One entry per number.** A new call of the same number replaces the entry, counts it and starts the 7 days again. A number that already waits with a to-do of its own gets no second entry.
* **Gone** when somebody marks it done (the number is emptied), by itself when the same number calls again and is helped (the row is deleted), and **7 days after their last call** (not 14) by the hourly job, which also runs while the switch is off. Erasure of the person, the workspace erasure and the export cover it as they cover every number of this table.
* **API:** `GET /today` has an item of kind `hung_up` (`ref` = `<hung_up|not_through>|<seconds on the line>|<how many calls>`, target the call; `customer` is the contact's name when the number is a contact's, else "A caller"; the number is only in `call_back`, for Owner, Admin and Sales). `call_back` has a new field `why`: `null` for every other to-do, else `hung_up` or `not_through`. Marked done with the existing `POST /calls/{id}/handled`.
* **Web:** the same switch name. On: a card "Call back" with the seconds, the number of calls, the last three digits, and a `tel:` button. Off: such an item is left out.
* Switched off again after use: nothing new is written; entries already there stay until done or 7 days.
* **Turn it on only after the public privacy text says so** (the sentence is at the end of this page).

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

**Before `HUNG_UP_CALL_BACK` is turned on, add to the "Calls" row** (English; the other languages follow it):
> If a caller hangs up before they were helped, or we cannot take the call, we also keep their full number, only so that a person at your business can call them back. It is removed when you mark it done, when the same number calls again and is helped, and in any case 7 days after their last call.

Retention section: "The number of a caller who hung up or could not get through: until it is marked done or the same number calls again and is helped, at most 7 days after their last call."
