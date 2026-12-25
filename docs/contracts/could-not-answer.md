# Contract: questions the assistant could not answer (25 Dec 2026)

Switch `COULD_NOT_ANSWER` (API, worker and web; off by default). Migration 20261231998830. Code: `services/ai-api/app/not_answered`, `apps/web/lib/not-answered`.

## Where the questions come from
- **An incoming call.** The summary after the call is asked for one more field: questions about the business that the assistant did not answer, in the caller's words. Code keeps a question only when those words stand in the transcript, without the sentence in which the caller says who they are, and never one about their own order or payment.
- **A WhatsApp message** answered automatically: the same field and checks. Questions about money are left out there (the reply never states a price; the Owner answers it).
- Practice, Talk now, test calls and calls we make write nothing down.

## Routes (Owner and Admin; 404 while the switch is off)
`GET /v1/tenants/{t}/ai-assistant/questions` -> `{ "items": [ { "id", "question", "topic", "times", "asked_at", "sources": ["call","whatsapp"], "about_price", "note" } ] }`: at most 20, newest first, the same question once (same words, or the same topic in another language). `note`: `answer_gone` (answered, but its line is no longer in the notes, for example after going back to an earlier version) or `asked_again` (somebody was left without the answer after it was saved), else `null`.

`POST .../questions/{id}/answer` `{ "answer": 2 to 300 characters, "language": "en|te|hi|kn" }` -> `{ "question", "answer", "calls" }`. The pair becomes one line of the shop's notes, `- Q: ... A: ...`, at the end of "Common questions" (added in `language` when the notes have none); the same question replaces its line. There is no second store: calls, WhatsApp and Talk now read the notes already.
`calls`: `yes`; `price_list` (a call leaves the amount out: calls tell prices from the price list only, and only when asked); `no_room` (the notes are too long for a call); `unknown`.
Refusals: 422 `answer_not_allowed` (asks for an OTP, password or card number, or denies being an AI), 422 `notes_full`, 422 `not_for_schools` (the notes' own school rule), 409 `context_changed` (tried twice), 404.

`POST .../questions/{id}/not-needed` -> `{ "closed": true }`: the whole group is off the list, and new askings of it stay off for the 90 days that row is kept.

## Safety
The notes stand below the assistant's own rules (danger, privacy, OTP, card, ID, honesty about being an AI), so an answer cannot override them. In a call's pack these lines come right after the owner's own rules and before the other notes.
