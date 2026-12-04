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

## After the second independent review (2 Dec 2026): an allow-list, not a deny-list
* **Photos and the catalogue go out ONLY when nothing else is in the message.** After taking away the matched item's own name words, a colour that item has, the photo / catalogue / "send" cue words, greetings and politeness, and a small CLOSED filler list (please, thanks, anna, garu, ji, akka, bhai, hi, hello ... and the same in Telugu, Hindi and Kannada, script and Latin spelling), NOTHING may be left. Any other word and ANY digit (a number, a phone number, a budget) means the message asks for something else (money, a person, a complaint, a second item, "to my friend", "book it", "courier to Delhi", "by tomorrow"): nothing is sent and the usual reply path answers and holds it with its own rules. The money list of the gate stays as a second net (a held money request is still logged as `asked_you` / `money`).
* **Every check reads the raw text AND the normalised text** (NFKC, zero-width removed, lower case, white space collapsed), including the person and complaint check ("Call  me", zero-width and full-width letters).
* **"Are you a bot / is this AI / manishena / insaan ho / ఇది రోబోనా" in the same message** (`app.opening.honesty.is_identity_question`): nothing is sent; the usual path runs and admits being an AI.
* **An opt-out anywhere in the message** (`request.mentions_opt_out`: stop, unsubscribe, opt out, "don't / do not call or message", "call karna mat", "call చేయకండి", "కాల్ చేయకండి", "कॉल मत करो", "ಕರೆ ಮಾಡಬೇಡಿ", and the whole-message words of `app/whatsapp/optout.py` as words anywhere): nothing is sent; the usual path (the ingest's opt-out rules and the drafter) handles it.
* **The matcher**: a word that is no name word or colour of the chosen item blocks ("banarasi silk green" is not "Mysore Silk Green"); a refused colour blocks ("not maroon", "maroon kadu", "మెరూన్ కాదు"); colours in Telugu, Hindi and Kannada (script and Latin: lal, hara, neela, pacha, nalla, tella, kala, safed ...) are colours the item must have; a number is never a name hit (an item named only by a number can no longer be matched; "sarees around 5000" gives none); a second thing that is not in the catalogue blocks.
* **"More / other / wrong"** in Hindi, Telugu, Kannada (aur dikhao, inka pampandi, marinni, vere, alag, galat photo, idi kadu, వేరే, మరిన్ని, दूसरा, ಬೇರೆ ...) and "not matching" are not a fresh request: the same photos are never re-sent.
* Known and kept: a business item whose name looks like a money word (Payal, Dhara) is held at the gate (a safe false hold, the Owner decides); "green border" matches an item literally named "Green Border ...".
