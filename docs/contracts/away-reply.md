# The "assistant is away" reply: the API contract (C1 -> C2, 9 Dec 2026; migration 20261231997901, pgTAP 359)

Purpose: a customer who writes to the shop on WhatsApp is never met with silence while nothing answers by itself. OFF unless the Owner switches it on.

## Routes (`/v1/tenants/{tenant_id}/ai-assistant`)
| Route | Who | Body and answer |
|---|---|---|
| `GET /away-reply` | any member | `{enabled, texts: {<lang>: text}, defaults: {en, te, hi, kn}, changed_at, sent_today, daily_limit: 200}` |
| `PUT /away-reply` | Owner (a second factor only if the Owner has turned one on) | `{enabled: bool, texts: {<lang>: text}}` -> the same object. `texts` are the Owner's own words per language (en, te, hi, kn, ta, ml, mr), 1 to 500 characters each; `422` for anything else. Every change is audited (`assistant.away_reply_changed`). |
`503 away_reply_unavailable` when the system has no repository. `defaults` are the built-in sentences used for a language the Owner saved no text for (Telugu is checked by a native reader through the owner; Hindi and Kannada are DRAFTS, shown as such).

## What the worker does (every tick, after the automatic reply, before the outbox dispatch)
For a WhatsApp message that the database says nobody will answer by itself, it sends ONE text through the OUTBOX (category `reply_to_inbound`, source `assistant`), so EVERY per-message rule applies: consent, STOP, the 24-hour window, quiet hours, daily limits, the kill switches, the AI line. The text is, in order: the Owner's text in the workspace's main language; the Owner's English text; the built-in sentence for the main language; the built-in English sentence.
A message waits for the away reply only when ALL hold: the switch is on; sending is on platform-wide; the message is the customer's newest WhatsApp message, within 24 hours and with words (not a picture or voice note); nobody has written since; the automatic reply is NOT going to answer it (it is off, or the assistant is paused, or this chat is handed to a person) and has not looked at it; the same customer has not had an away reply in the last 12 hours; the workspace is under 200 a day.
Nothing here reads outside the workspace. The text carries no price, name or time of opening: it says the shop will reply when it opens.
