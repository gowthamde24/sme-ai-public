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
1. Settings: one switch per type with one plain line each; the money rule in bold ("Anything about money always comes to you"); the daily limit. While `sending.reason` is `whatsapp_not_connected` (not for `sending_off`, every switch off): "WhatsApp sending is not connected, so nothing is sent yet."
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

## Asked for on a call (25 Dec 2026; branch `planner/call-samples`, migration `20261231998826`, not deployed; `CALL_SAMPLES`, off by default)
A caller asks on the phone to see photos ("send me photos of the green ones"). For every business type: the photos are those of the business's own items. The caller is answered during the call and the call goes on. A business with no published photo (often a lab, a clinic, a school, a repair service) offers nothing and is asked nothing: its call is the usual one, whatever it chose. No line names a kind of business.

**The business chooses.** `GET ""` has `on_call`: `null` while `CALL_SAMPLES` is off, else `{"samples": "todo" | "whatsapp", "blocked_by": null | "whatsapp_not_connected" | "automatic_sending_off" | "first_message_not_approved"}`. `PUT ""` takes `{"on_call": {"samples": "whatsapp"}}` (Owner; alone or with the other fields; 422 `call_samples_off` while the switch is off). The default is `todo`: then a call is exactly what it was before. `blocked_by` says why photos could not go even with "whatsapp" (they become a to-do, except that `automatic_sending_off` holds the message for approval and `first_message_not_approved` stops only callers whose WhatsApp window is closed). An AI employee with `may_send_media: false` never sends.
Second factor: as for every Owner setting, only a person who turned the authenticator on is asked for the code (ADR 0115). An Owner without one saves with no extra step.

**How it runs.** Code hears the wish (English, Telugu, Hindi, Kannada; script and Latin letters), not the model. The call says "One moment, let me look at the photos" at once, then the database decides, then the call says what is true. No line says "sent". Anything else asked in the same breath is answered by the model after it.
* Heard as a wish: photos, pictures, a catalogue with a word of sending or showing, or with WhatsApp. With only "want" ("I want to see photos") the call asks first: "Shall I send photos on WhatsApp?", and a yes sends what was meant. "Sample" counts only with a word of sending or showing, or with WhatsApp, and never where it is one that is taken (blood, urine, water, "sample collection"). A photo frame, an album, a photo shoot and passport photos are things to buy, not photos to look at.
* Also a wish, without a word for photos (26 Dec 2026): items of this business, or what was just spoken of, on WhatsApp ("any maroon sarees, send them on WhatsApp", "WhatsApp me the 3 BHK"). Every other word in the sentence must be a known small word: one that is not (an address, a price, later, an order, somebody else) and the model answers. "Send it" without WhatsApp counts only as a yes to our own offer of photos. That yes counts whatever statement follows our offer, not when another question of ours does (then only a yes that says send), and it must be clean in the same way.
* Photos for later ("send the photos tomorrow", "ఫోటోలు తర్వాత పంపండి") are not sent at once: the model answers. "Yes, both" sends the two items our line named; when it is not clear which two, the model answers. A figure of an item's name ("iPhone 15") is no quantity.
* Whatever else the turn says stays over for the model, which answers it after the photo line ("ఫోటోలు పంపండి, లొకేషన్ పంపండి": the location). Only politeness, a yes, an item, an occasion leave nothing over. The photos are chosen without that part when it clearly names something else (a place, an order, a price, a visit) and no item; one unknown word in it and the whole turn is read, as before.
* In a call that can send photos the model's "the photos go to this number" is a claim like "I sent them": the real state is said instead. A business that sends none from calls: unchanged.
* "Have you sent it?", "they did not come", and any sentence of the model that claims more: the real state (`CallSamples.state`; the guard itself is in `follow-up.md`, "Photos on a call", and works without this switch).
* Which photos: at most 4, one per item, only items that are shown, that the assistant may tell and that are not sold out. The caller's words choose (item, material, colour, "3 bhk"); nothing named: what was just spoken about, else the newest items.
* Named but not found: nothing is sent, no line says the business does not have it, and the business gets a to-do with their words (`captured.samples_asked`, for example "green patola").
* At most 3 messages per call; the same photos are not sent twice in a call; `daily_limit_per_customer` counts too.

| situation | what happens | what the call says |
|---|---|---|
| the caller wrote on WhatsApp in the last 24 hours | the photos go at once, at night too | "I am putting the photos on WhatsApp for you now" |
| they did not | an approved first message goes; the photos follow when they answer | "A short WhatsApp message is coming ... please reply to it" |
| the same between 21:00 and 09:00 | that first message waits until 9 | "In the morning a short WhatsApp message comes" |
| automatic sending is off, or a rule holds the message | it waits for approval | "We have your request for the photos now" (also for the next item they ask for, until that message has really gone) |
| do-not-contact list, "Not a customer", a chat not confirmed or taken over by a person, landline or foreign number, WhatsApp not connected, no approved first message | nothing is sent; a to-do with the number | "I cannot put the photos on WhatsApp myself just now. We have your request." |
| hidden number | nothing | "Please write to us on WhatsApp and ask for the photos there" |

**A first message that did not arrive (26 Dec 2026, migration `20261231998841`).** Accepted by WhatsApp is not delivered: a first message whose delivery failed (the status webhook) is no greeting. One that was reported as delivered or read has arrived, also when a failure is reported for it before or after.
* One new attempt where it can help (too many messages, a passing fault). None when WhatsApp cannot reach the number (7 days), when two failed, or for any other reason (24 hours): `no` / `cannot_start`, so the call says the to-do line, the to-do is written with what was asked for and the number, and nothing is asked of the caller.
* No payment method at Meta (131042): no first message for anybody of this business, until a first message is delivered or a person of the business sends one again. First message = the customer's 24 hours were not open when it was made: photos or a line sent into an open chat end nothing. A refusal at the send itself (`failure_code` `payment_needed`, migration `20261231998886`) counts like one from the webhook. Nor does a later failure of another kind. The call then offers no photos on WhatsApp and does not ask about the visit's details there (`starts: false`). Somebody inside their 24 hours still gets the photos. The Owner sees one item on Today (`today-summary.md`, `whatsapp_payment_needed`).
* The photos behind a failed first message wait on: if the customer writes by themselves, they go.

* The answer that opens the window: the waiting photos go if they are still shown and the call was at most 7 days ago; else the business gets an open ask ("Photos: ..."). A "no" or a stop word ANYWHERE in the answer sends nothing (`app.call_samples_answer`): a clear refusal ends it; in doubt ("who are you?", "not that one", a voice note) the business gets the same open ask.
* An answer that only asks for these photos ("yes please send me the photos of ...") is marked as answered. The reply worker's door (`scheduler_send_on_request_submit`) refuses photos that went to this person because of the call and still wait, or went in the last 10 minutes (`already`). A question beside the yes is still answered by the assistant.
* The message: one fixed sentence and the item names. No price. The AI line is added as on any first automatic message.
* Kept: consent event (WhatsApp, explicit, spoken, `call:<id>`; never marketing; an earlier stop is not lifted), the lead's note, a row in this log, an audit event without words.
* Turning `CALL_SAMPLES` off stops new sends. Photos that already wait still go when that customer answers; the migration's header has the line that stops those too.

**Works without a new Meta template:** callers with an open window, and everybody else in a workspace whose `continue_chat` template is approved.

**Better first message (TEXT ONLY, not submitted to Meta).** Name `call_samples`, category UTILITY, purpose `followup`, one quick-reply button. It is used before `continue_chat` as soon as an approved template of this name exists. Meta may put it in MARKETING: then our own rule stops it for people without marketing consent, and `continue_chat` is used. Drafts other than English need a native speaker. The button is read as any reply; sending the button itself is not built (our templates have only the stop button), so without it the text must say "Reply YES".
* en: `Hello {{1}}, you asked {{2}} for photos on the phone just now. Tap the button below and we will send them here.` Button `Send photos`
* te: `నమస్తే {{1}}, మీరు ఇప్పుడే phone లో {{2}} ని photos అడిగారు. కింద ఉన్న button నొక్కండి, ఇక్కడే పంపిస్తాం.` Button `ఫోటోలు పంపండి`
* hi: `नमस्ते {{1}}, आपने अभी phone पर {{2}} से photos माँगे थे। नीचे का button दबाइए, हम यहीं भेज देंगे।` Button `फ़ोटो भेजें`
* kn: `ನಮಸ್ಕಾರ {{1}}, ನೀವು ಈಗಷ್ಟೇ ಫೋನ್ ನಲ್ಲಿ {{2}} ಅವರನ್ನು ಫೋಟೋಸ್ ಕೇಳಿದ್ರಿ. ಕೆಳಗಿನ ಬಟನ್ ಒತ್ತಿ, ಇಲ್ಲೇ ಕಳಿಸ್ತೀವಿ.` Button `ಫೋಟೋ ಕಳುಹಿಸಿ`
