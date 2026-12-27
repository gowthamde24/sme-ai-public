# Contract: appointment booking (C1 -> C2), 14 Nov 2026

The app says **appointments**; the API keeps the name `visits` (one engine: `docs-private/plans/appointment-booking.md`). Base `/v1/tenants/{tenant_id}`; every route below exists on staging once PR #620 is deployed. Times are India time; `date` is `YYYY-MM-DD`, `slot_start` is `HH:MM` (a start on the slot grid). Roles: every member reads; Owner, Admin and Sales book, move and cancel; Owner and Admin change the settings and the staff.

## 1. Settings (the open hours, slot length, places, buffer, closed days)
`GET /visits/settings` and `PUT /visits/settings` (Owner, Admin):
```
{ "weekly_hours": { "mon": {"open":"10:00","close":"20:30"}, "tue": ..., "sun": null },   // all seven keys; null = closed
  "closed_dates": ["2026-11-14"],            // holidays and closures, at most 200
  "slot_minutes": 30,                        // 15 | 20 | 30 | 45 | 60 | 90 | 120
  "max_parallel": 2,                         // places per slot when the business has NO staff list
  "buffer_minutes": 0 }                      // NEW: 0..60, a gap after every booking (same person and the places count)
```
`GET` also returns `staff_count` (active staff members) and `is_default` (true until the business saved its own).

## 2. Staff (optional)
* `GET /visits/staff` -> `{items:[{id, name, weekly_hours|null, active}]}` (any member).
* `PUT /visits/staff/{staff_id}` `{name (1-60), weekly_hours: {mon..sun: {open,close}|null} | null, active}` (Owner, Admin). The id is yours (`crypto.randomUUID()`): a retry changes nothing twice. `weekly_hours: null` = the business's opening hours. A person who left is `active:false`; staff are never deleted (past visits keep their name).
* With NO active staff, a slot has `max_parallel` places, exactly as before. With staff, **each active staff member who works at that time is one place** (`max_parallel` no longer counts) and one person can never be booked twice at overlapping times (database constraint, buffer included).

## 3. Slots
`GET /visits/slots?date=2026-11-03[&staff_id=...]` ->
```
{ "date", "open", "reason": null|"closed_day"|"closed_date"|"past", "slot_minutes", "max_parallel", "buffer_minutes", "staff_count",
  "slots": [ { "start":"11:00", "starts_at", "ends_at", "capacity": 2, "free": 1,
               "staff": [{"id","name"}],     // the staff members free for this slot ([] when the business has no staff)
               "blocked": false,             // true: a connected Google Calendar says the owner is busy then (free is 0)
               "past": false } ] }
```
Offer a slot only when `free > 0`. `staff_id` shows that one person's slots.

## 4. Book, reschedule, cancel
* **Book** `POST /visits` `{visit_id (yours), lead_id, date, slot_start, party_size?, purpose?, note?, advance_paise?, staff_id?}` -> `{visit, replayed}`. `staff_id` left out = the first free person is given. Retrying with the same `visit_id` replays.
* **Reschedule** `POST /visits/{id}/change` `{date, slot_start, staff_id?, party_size?, purpose?, note?, ...}` (`date` and `slot_start` go together). A moved visit goes back to `booked`. It keeps its person when that person is free, else the first free one; `staff_id` alone changes only the person (same time).
* **Cancel** `POST /visits/{id}/cancel` `{reason?}`. A cancelled visit frees its person and its slot at once.
* Other steps unchanged: `/confirm`, `/arrive`, `/no-show`, `/complete`, `/visits/{id}/messages`.
* A visit row now has `staff_id`, `staff_name` (null when none).
* Refusals (all 409, the one error shape): `slot_full` (no free place or person, or the owner's calendar is busy: show the slots again), `slot_invalid`, `shop_closed`, `date_past`, `visit_state`; 404 unknown lead or visit; 422 bad input.

## 5. What the assistant does by itself (no screen needed, but show it)
Only when the owner switched on "the assistant may book visits" (My assistant settings, `may_book_visits`) and the visits module is on:
* **WhatsApp**: a customer who writes about booking gets the next free times numbered ("Reply with the number"); the number books it (`source: "assistant"`); RESCHEDULE moves their own next visit; a message that is nothing but a clear cancel cancels it (section 8), also "visit వద్దు" and the spoken forms in Telugu, Hindi and Kannada; "do not cancel" and "cancel my order" are not that, and a bare "వద్దు" cancels nothing (right after our visit message it is answered with the visit and the word CANCEL). A single word or number is answered in the language of our last message. Fixed words, English first; Telugu, Hindi and Kannada in everyday spoken words (27 Dec 2026), sent although no native reader has read them (owner approved unread, 24 Dec 2026).
* **Phone**: when the caller (a customer with a lead) agreed to one of the offered times, it is booked when the call ends. A caller nobody knows yet still lands on Today ("a caller wants to visit on...") for a person to book.
  A call knows today and the next seven days (25 Dec 2026, migration 20261231998820): every free time (told to the assistant as ranges, so a free time the caller names is agreed to and booked), and which days are closed, full or over. A later date is never promised: the caller hears that somebody gets back to them (WhatsApp or a call), and the call is on Today as `follow_up_owed` with the number; the day and time they wished are in the call's `visit_asked` (`day_text`, `time_text`), also in the Today summary's `call_briefs`.
* A visit the assistant booked is **confirmed by message on its own** (WhatsApp, through the outbox: consent, STOP, quiet hours 21:00 to 09:00 and the daily limit still apply), and gets the usual reminders (the evening before, and 2 hours before; settings under Reminders).
* **Talk live and the composer**: the assistant uses these same routes as tools (read the free slots, book, move, cancel; each change still goes through the plan card).
Draw `source: "assistant"` visits with a small "booked by the assistant" mark.

## 6. Google Calendar
`docs/contracts/google-calendar.md` (connect, status, settings `write_events` / `block_busy`, disconnect). When connected with `block_busy` on, busy times appear as `blocked: true` slots.

## 7. The confirmation on WhatsApp (25 Dec 2026; branch `planner/visit-confirm`, migration `20261231998828`, not deployed; `VISIT_CONFIRM_WHATSAPP`, off by default)
After a visit, appointment, table or site visit is booked, the customer gets one WhatsApp message: the business name, day, date and time, the address and map link when they are saved, and how to change it. No price. For every business type and for all three ways: booked on a call, booked in a WhatsApp chat, typed in by the business. **With the switch off everything is as in section 5**: no new query, route, field or word.

**The setting.** `GET/PUT /scheduler/settings` has `visit_confirmation_enabled` (boolean, default `true`; Owner saves it, left out = unchanged) and, read only, `visit_confirmation_blocked_by`: `null | "whatsapp_not_connected" | "automatic_sending_off" | "first_message_not_approved"` (the last one: only customers inside the 24 hours get it). With the switch off both are absent and sending the field is a 422, as for any unknown field. Screen: Settings, Automation, Visit reminders, "Send a WhatsApp confirmation after a booking".

**Before saving a booking.** `GET /visits/confirmation?lead_id=` (or `call_id=`, or `visit_id=`; exactly one, else 422; 404 with the switch off) -> `{will_send, reason, ticked, when}`. `will_send`: draw the box, first state `ticked`; else no box and the sentence of `reason`. `when`: `now | morning | done`. Send the box as `send_confirmation: true|false` in `POST /visits` and `POST /calls/{id}/book-visit`; left out = the business's setting.

| Question | What happens |
|---|---|
| Customer wrote on WhatsApp in the last 24 hours | The text message below, at once |
| Outside the 24 hours | An approved template of purpose `visit`: `visit_booked`, else the present `visit_confirmation`; in the customer's language, else English. Of each the new words (`visit_booked_spoken`, `visit_confirmation_spoken`; te, hi, kn; migration 20261231998851) once approved in that language, until then the old ones. None approved: no message, reason `first_message_not_approved` |
| Night, 21:00 to 09:00 | Into a chat the customer has open: at once (they are being answered). Everybody else: in the morning. A morning that comes after the visit: nothing (`too_late`) |
| Hidden number, landline | No message (`no_mobile`); on the call it is not offered |
| WhatsApp not connected, automatic sending off | No message, the call does not offer one, the screens say why |
| Do-not-contact, STOP, "Not a customer" | Never (`stopped`, `not_customer`) |
| Permission | The customer wrote to the business on WhatsApp, agreed before, or said yes on this call. That yes is kept as given on this call, for service messages, not for marketing. Otherwise `no_permission` |
| Moved | An unsent message is taken back; the new time is sent ("moved" when the first one had already gone) |
| Cancelled | An unsent message is taken back. If it had gone, nothing is sent by itself, the business tells the customer (decided 25 Dec 2026: no automatic cancellation message for now) |
| The same booking twice, two workers | One message per visit and time |
| Only wished, not booked | There is no visit row, so there is no message. Nothing says "confirmed" |
| An advance is asked for | No message (`advance`): a person tells the customer |
| Booked more than 24 hours before the switch goes on | Never written to |

The outcome is in `store_visits.confirmation_result` (`sent` = handed to the outbox, not "read").

**Not delivered** (26 Dec 2026; migration `20261231998842`). WhatsApp can accept a message and report minutes later that it did not deliver it. Then: the reminder is no longer held back by that confirmation; and the worker makes **one** new attempt, five minutes after the fault, when WhatsApp refused it for too many messages or reported it as not delivered for a passing or unknown reason. A time-out or a fault on WhatsApp's side while sending leaves open whether it went: it counts as given (no new attempt, and the reminder stays held back). No new attempt either: the visit is within 10 minutes, over, cancelled, moved or back to "booked"; the message is older than 24 hours; a person sent it; a reminder went in between; the business cannot start conversations (131042) and the customer has no open chat; it was already the second (`store_visits.confirmation_retried_for`). All checks of a first confirmation apply again. `scheduler_visit_confirmations_due` says `attempt: 2`, and the worker gives that message its own id.

**On the call.** After a time was agreed, once, and only when a message could really go: "Shall we send you the visit details on WhatsApp?" After a yes: "Then the details come there once the visit is confirmed." Never "sent". A caller who has written on WhatsApp before is not asked. "On another number" is a to-do for the business (`captured.whatsapp = "other_number"`, `follow_up_owed`) and nothing is sent. The words are in `app/telephony/visit_message.py`; the te, hi and kn lines still need a native reader.

**The text inside the 24 hours** (`app/visits/confirm_texts.py`; every sentence is taken from texts that were already approved):
> City Dental
> Your visit is confirmed for Wednesday, 4 November at 3:00 pm.
> 12 Test Street, Testville
> https://maps.app.goo.gl/...
> To change it reply RESCHEDULE, to cancel reply CANCEL.

The Telugu confirmation is the owner's own text (owner approved, 27 Dec 2026): everyday English words in English letters, day and month too, the time with the part of the day. The owner also read and approved the Telugu moved (the automatic message), cancelled, reminder, free times, time taken (its first sentence) and told-the-team texts (owner approved, 27 Dec 2026). The other Telugu texts, among them the longer confirmation a person sends, the chat's own "moved" answer and the passed-on request, and all of hi and kn follow the same style, are owner approved unread (24 Dec 2026) and were not read by a native speaker.
> City Dental
> మీ visit confirm అయింది అండి 👍
> Monday, 28 December, ఉదయం 11 గంటలకి.
> 12 Test Street, Testville
> https://maps.app.goo.gl/...
> Time మార్చాలంటే RESCHEDULE అని, వద్దనుకుంటే CANCEL అని reply చేయండి.

**One confirmation** (27 Dec 2026): `POST /visits/{id}/messages` with `confirmation` answers with the message that is already there (`replayed: true`) when the present time was confirmed by the worker or by a person, in any language, and that message is waiting or was sent and not lost. A moved visit, a lost message or an advance still make a new one.

**The template to submit at Meta, not submitted:** name `visit_booked`, category **utility**, purpose `visit`. `{{1}}` first name (sample "Ravi"), `{{2}}` business and address on one line (sample "City Dental, 12 Test Street, Testville"), `{{3}}` time (sample "Wed 04 Nov, 03:00 PM"). No map link: a template value here is plain text.
* en: `Hello {{1}}, your booking with {{2}} is confirmed for {{3}}. To change the time or cancel, please reply here.`
* te: `నమస్తే {{1}}, {{2}} లో మీ బుకింగ్ కన్ఫర్మ్ అయింది. సమయం: {{3}}. టైమ్ మార్చాలన్నా, క్యాన్సిల్ చేయాలన్నా ఇక్కడే రిప్లై ఇవ్వండి.`
* hi: `नमस्ते {{1}}, {{2}} में आपकी बुकिंग कन्फ़र्म है। समय: {{3}}। समय बदलना या कैंसल करना हो तो यहीं रिप्लाई करें।`
* kn: `ನಮಸ್ತೆ {{1}}, {{2}} ನಲ್ಲಿ ನಿಮ್ಮ ಬುಕಿಂಗ್ ಕನ್ಫರ್ಮ್ ಆಗಿದೆ. ಸಮಯ: {{3}}. ಸಮಯ ಬದಲಿಸಲು ಅಥವಾ ಕ್ಯಾನ್ಸಲ್ ಮಾಡಲು ಇಲ್ಲೇ ರಿಪ್ಲೈ ಮಾಡಿ.`

These are drafts; te, hi and kn need a native reader before they are submitted.

**Shared with "photos on WhatsApp during a call"** (`send-on-request.md`): the rules for the 24 hours, the mobile number and the spoken permission are `app.wa_window_open`, `app.wa_mobile`, `app.wa_wrote` and `app.wa_spoken_consent` in migration `20261231998828`, which also makes the photo function use them. So `20261231998826` goes first.

**Order and way back.** Migrations 998826, 998828; then the switch on api **and** worker; then a real test with the owner's own number. Off again: the switch, on both; bookings are then confirmed as in section 5.

## 8. When a customer answers our visit message, and the evening reminder (27 Dec 2026; branch `planner/visit-replies`, migration `20261231998848`, not deployed)
Our message says "To change it reply RESCHEDULE, to cancel reply CANCEL". So these words are answered, for every business type, whatever the business's other switches are: automatic replies off, no AI employee on WhatsApp, the assistant off in this chat, "Is this a customer?" open, a person on the phone app some hours before, the daily limit.

**Who.** A customer with a coming visit (booked or confirmed) to whom a message about it went (its confirmation, its reminder, or any message since the booking that names the two words). A message to which a person of the business has already answered is left alone. New bookings by chat stay under the business's switches, as before; every other message too.

| The customer writes | "The assistant may book visits" on | off |
|---|---|---|
| RESCHEDULE, or a change word with a word for the time or the visit, and no "do not" | the free times, numbered | the visit stays; open item for the team, "I've told our team" |
| the number after that offer | the visit is moved; too old, not in the list or just taken: the times again | - |
| a clear cancel: the WHOLE message is "cancel", "please cancel my visit", "visit వద్దు" ... | that visit is cancelled, and they are told which (day and time) | the visit stays; open item, "I've told our team" |
| anything else with such a word ("don't cancel", "cancellation charges?", "cancel my order") | nothing changes: they hear which visit they have and the two words; open item for the team | the same |

* **A wrong cancel is far worse than one question more.** `app/autoreply/visit_intent.py` is an allow-list; the usual reply reads messages with it too. Only what the customer wrote LAST counts: "Cancel", then "sorry, I will come" cancels nothing. A cancel is carried out when it is at least 25 seconds old, so usually in the worker's next round.
  A bare "Cancel" is clear only when the last message of the business before it was about the visit: from our outbox, or written by the shop on its WhatsApp phone app (`app.visit_link`, in the database, under the lock of the cancel). Behind "Your parcel is ready. Shall I send it?" nothing is cancelled: they hear which visit they have and the two words, and the team gets the item. The away message is looked past. "cancel it" also needs that the customer sent nothing in between. Words that name the visit ("cancel my visit") are clear anyway; RESCHEDULE always works. A number answers "which visit?" only when that question was the last message of the business. A thank-you right behind an unanswered "Cancel" leaves the cancel as it is. A photo, sticker, document, place or contact card without words is no newer word (a caption is). A voice message, or anything we cannot read, may be a "no": nothing is cancelled or moved, they hear which visit they have, and the team gets the item.
* **No second answer beside it.** While such a message is not read for visit words yet, or its cancel is held, the away message (at most 15 minutes) and the usual reply (at most 2 minutes) leave it alone (`app.visit_words_open`).
* "Change the delivery date" or "order date" is no wish about the visit unless the visit is named: no visit times are offered.
* **Which visit** (`scheduler_visit_wish`): the one our last message about a visit named. Two are coming and it is not clear: a numbered list, and the number names the visit (24 hours, migration `20261231998857`; before, 30 minutes). Our last message was about a visit that is over or cancelled: they are asked, not cancelled. One customer message cancels or moves at most once, also when it is looked at again, and "cancel please" right after "cancel" never cancels a second visit.
* An unpaid (read-only) account sends nothing, so nothing is changed: the team gets the item.
* **Hours late is no answer** (migration `20261231998856`). A message that is older than 2 hours when it is first read (the worker was down, or a release came after it) gets no automatic answer and changes nothing, not even a clear cancel: the team gets the item, as for an unpaid account, and the message is not handed over again. The same when the visit's time passed while the message was waiting (`20261231998859`). A late message that is not about the visit stays with the usual reply (seen live 27 Dec 2026: a RESCHEDULE of 12:37 answered at 17:09).
* **A number is good for a day** (migration `20261231998857`). An offer of times holds for 24 hours, as long as nothing newer was offered and nothing else of the business reached them between the offer and the number (a bare "3" may answer that): what was SENT, or written on the shop's phone; to the same number, also when it is saved as two contacts; a draft or a message in the queue does not count, nor the away message (`app.visit_offer_stands`, `20261231998859`). When the number comes, its time is checked again: free = booked or moved. Else fresh times, never silence, with the true reason: less than 30 minutes away or past (`too_near`: "that time can no longer be booked"), taken by somebody else (`taken`), or the shop changed its hours (`not_open`: the times without a reason). No place is held by an offer. A number that is read more than 2 hours late is the one exception to the rule above: when its offer stands and the time is free, it is booked or moved and the customer hears it, because they asked for exactly that; anything else about it goes to the team without a message. Who has a coming visit by then (the shop booked it) gets no second one and hears its day and time. If the shop cancelled the visit that was to be moved, the team gets the item and the customer hears that.
* **The times offered in a chat** (to move a visit, and for a new visit): never earlier than 2 hours from now, at most two on one day and those at least 2 hours apart, then the next open days, up to 8 days ahead; nothing free = an open item for the team, because the answer says that somebody will write; for a move never the time they have already (`app.visit_offer_times`, migration `20261231998856`). The times of a phone call are not changed.
* No saved opening hours: the team, as in section 5. One word is answered in the language of our last message.
* Never passed over: STOP and do-not-contact, "Not a customer" (not even read), erased people, consent, the content rules (a complaint waits for an OK), the platform's switch, the business's automatic sending (off: the answer waits for an OK on Today), an unpaid account, the guard of 100 automatic messages a day to one customer (998844). At night it goes at once: they are writing now. The answer counts for the daily limit of other messages.
* **Nobody is left in silence.** An answer that cannot go puts an item on the open list (`GET /price-asks`, kind `follow_up`): `Visit request changed: read the chat. Wants another time. Visit: Mon 28 Dec, 11:00 am` (or `Wants to cancel`). Today draws it in the reader's language (`today/visit-request.ts`). A customer who said STOP and writes CANCEL is cancelled without a message, and the team sees it.
* The worker does this before the usual reply (`app/autoreply/visit_words.py`, no model). On where `VISIT_CONFIRM_WHATSAPP` or `AUTO_REPLY_ENABLED` is on.

**One message, not two.** With `VISIT_CONFIRM_WHATSAPP` on, a customer who books or moves in the chat gets the confirmation (day, time, address, map) at once as the answer. The short "booked" / "moved" answer goes only when the confirmation cannot go or waits for an OK. A confirmation that a person sent by hand for this time is never followed by the automatic one.

**The evening reminder** is not sent when a confirmation went (or is on its way) and the visit was booked, moved or confirmed on the same India day or in the last 12 hours. Without a confirmation, or with one that is held, blocked or surely did not arrive, the reminder goes: it is the first they hear, and for an early visit the only one. The reminder some hours before stays, unless the confirmation went less than 3 hours before it. A visit that is cancelled or moved takes back a reminder that has not gone yet.
