# Contract: send what the customer asks for on WhatsApp (C1 -> C2), 1 Dec 2026. Contract first: not built yet. Flag `SEND_ON_REQUEST` (404 while off).

When a customer asks, the assistant sends it without asking the owner. **Money always asks the owner**: a discount, a changed or negotiated price, a payment or payment link, a refund, dues or credit.

## What can be sent (each has its own switch, all OFF until the owner turns it on)
| type | what goes | only when |
|---|---|---|
| `photos` | up to 4 of the business's own catalogue photos of what was asked for | the item is in the catalogue and has photos |
| `catalogue` | the business's own catalogue (items marked to show) | it has items |
| `booking_details` | the date, time and place of the visit or appointment | the booking belongs to the person asking |
| `quote` | a quote made ONLY from saved prices by the quote engine, checked by the database | every line has a current saved price and nothing is changed. A missing or expired price, a discount, a changed or negotiated figure, a custom line or any doubt: the owner is asked |

Always: only what was asked; nothing invented and nothing from the internet; WhatsApp permission; the 24-hour window or an approved template; STOP stops it; at most N sends a day to one customer. Where WhatsApp sending is not connected nothing is sent and nothing is shown as sent.

## Routes (prefix `/v1/tenants/{t}/send-on-request`)
* `GET ""` (Owner, Admin) -> `{types: {photos: {on}, catalogue: {on}, booking_details: {on}, quote: {on}}, daily_limit_per_customer: 5, sending: {connected: boolean, reason: null | "whatsapp_not_connected" | "sending_off"}}`
* `PUT ""` (Owner, second factor) a patch: `{types: {photos: {on: true}}, daily_limit_per_customer: 1..20}`.
* `GET /log?cursor&limit` (Owner, Admin, Sales) -> `{items: [{id, at, lead_id, name, type, what: ["Kanjivaram maroon"], outcome: "sent" | "queued" | "waiting_for_window" | "asked_you" | "not_sent", reason: null | "money" | "no_permission" | "window_closed" | "stopped" | "daily_limit" | "nothing_to_send" | "not_their_booking" | "quote_needs_you" | "not_connected" | "type_off"}], next_cursor}`
* An AI employee can only narrow this: its `autonomy.may_send_media: false` stops `photos` and `catalogue` for it.

## Screens
1. Settings: one switch per type with one plain line each; the money rule in bold ("Anything about money always comes to you"); the daily limit. While `sending.connected` is false: "WhatsApp sending is not connected, so nothing is sent yet."
2. The log: who asked, what, what happened, why not. `asked_you` opens the held draft in Chats.
3. Today shows one line when something was sent or is waiting: "3 sent on request today" (a server sentence, no new card type).

## After the independent review (2 Dec 2026)
* **Nothing is sent when the message also asks for a person, complains, or asks about money/price**: the hand-over rules of the draft (`app/autoreply/rules.py`) run BEFORE the gate; the usual path then drafts and holds it for the Owner. Photos that come with a price question are the Owner's; a quote request is still the quote type's own.
* The money list is normalised (NFKC, zero-width, nukta dropped) and wider (discount/negotiation, payment and payment apps, bank details, refunds, dues/credit in English, Telugu, Hindi, Kannada, script and Latin). It is best effort: a miss sends PHOTOS only.
* A message is a request only when it is nothing else: any other question in it (delivery, timings, "what/when/where/how") makes it the usual reply; offers ("I will send you my photos"), "wrong photos / more / again / another" are not requests. Repeats are limited by the daily limit.
* The matcher: at least half of the item's name words and one that is not a colour must be in the message, and a colour in the message must be a colour of the item; two items that fit give none. Names in Telugu script, or digits under 3 characters, can never match (the usual reply answers).
* A removed photo is never listed or sent; a refusal by the outbox no longer marks the enquiry done (outcome `refused`): the usual reply still goes.
