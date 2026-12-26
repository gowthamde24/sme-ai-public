# The assistant calls back a person who hung up (`HUNG_UP_AUTO_CALL`, off by default)

25 Dec 2026, migration `20261231998839`. Built, not switched on. It stands on "A caller who hung up" (`caller-number.md`, `HUNG_UP_CALL_BACK`), where a PERSON calls back. **Production has not yet made a real outgoing call, so nothing may say that this works.**

## What it is

One narrow kind of outgoing call, `return_call`. The rule for every other call is unchanged: a phone call is still no written request (`no_proof_of_request`, `20261231987300`), and neither a consent id nor an enquiry makes a `return_call` allowed. A call of any other purpose or approval that carries the proof of a return call is refused.

It is placed only if ALL are true:

1. `HUNG_UP_AUTO_CALL` and `HUNG_UP_CALL_BACK` are on, the provider is VoiceLink, and everything a real outgoing call needs is on (`OUTBOUND_REAL` and the rest of the gate).
2. The business's Owner turned it on (`GET` Owner and Admin, `PUT` Owner `/v1/tenants/{id}/calls/return-call`, `{enabled}`; answer `{available, enabled, updated_at}`; `409 return_call_unavailable` while the platform's switch is off). Off by default, audited.
3. That number called this business's own number in the last 2 hours and still waits in "Needs you" (nobody called them, they did not ring again and get help). Offered from the third minute on, so that they can ring again themselves.
4. It is the first time: never after a second hang-up, and one such call to a person in 7 days.
5. Not on the do-not-call list, not a stopped or erased contact, not "Not a customer", not a phone of the business itself (its numbers, its hand-over phones, its members' phones).
6. The gate as for every call: 10:00 to 21:00 India time and the business's own calling hours, credits, daily limit, complaint pause, staff pause, the business's own verified number, usage accepted. DND "unknown" does not refuse it, because the person rang first; DND "yes" does.

The proof is written before anything is dialled: `phone_calls.returns_call_id` of the outgoing call is the id of the incoming call (one call back for one incoming call). If it cannot be written, nothing is dialled.

## What it says

Who is calling (the AI mention follows the business's own setting for incoming calls), that the person had called, and how it can help (`app/telephony/return_words.py`; te, hi, kn, ta, ml and mr are drafts no native speaker has heard). Never an offer; a price only when asked. "Please don't call" ends it and puts the number on the do-not-call list at once. If they are helped, the entry leaves "Needs you"; otherwise it stays, for a person.

## How it runs

The worker (same switch) asks `POST /v1/internal/telephony/return-calls`, `return_call_due` offers people, `return_call_take` takes one for good, then the ordinary placer and gate decide. A person is let go again only when nothing was decided (the line was busy with another start). After any refusal or surprise they are not tried again.

## What is kept

`workspace.return_call_settings` (the switch) and `workspace.return_calls` (the incoming call's id, a keyed one-way hash of the number, the outgoing call, a refusal word): deleted by the hourly job after 8 days. No client role reads them.

## The public privacy notice contradicts this today

`apps/web/lib/legal/privacy-text.ts` must be changed, by the owner's decision, before `HUNG_UP_AUTO_CALL` is turned on. Proposed English (the other languages follow it):

1. Section 2, today: "it does not contact anyone who did not ask to hear from the business, and someone who says STOP is added to the do-not-contact list."
> it contacts only people who asked to hear from the business, with one exception: if the business has turned this on, and someone calls its number and the call ends before they were helped, the assistant may call that number back once, within 2 hours, to ask how it can help. They did not ask for that call; they called first. Someone who says STOP is added to the do-not-contact list and is not called again.
2. Section 7 ("we never"), today: "Call or message people who did not ask to be contacted."
> Call or message people who did not ask to be contacted, except one return call to a number that called the business itself, if the business has turned that on (section 2).
3. The "Calls" row, one more sentence:
> If the business has turned on return calls, we also keep a scrambled, one-way form of the number for at most 8 days, only so that the same number is not called back again.
