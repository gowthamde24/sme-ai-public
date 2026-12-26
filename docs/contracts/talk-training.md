# How I talk to customers: the API contract (C1 -> C2; owner, 5 Nov 2026; job calls-like-a-pro part 3)

Settings -> AI assistant -> "How I talk to customers". The Owner trains how the assistant speaks on calls. Base `/v1/tenants/{tenant_id}`. Errors: `{error:{code,message,...}}`.

| Method and path | Who | Answer |
|---|---|---|
| `GET /talk-training` | Owner, Admin | `TalkTrainingOut` |
| `PUT /talk-training` | Owner, second factor (`403 mfa_required`) | body = `TalkTraining` (the whole document) -> `TalkTrainingOut`. `422 talk_training_invalid` with `reason`: `price_or_promise`, `too_many_questions`, `too_many_never_say`, `too_many_objections`, `too_many_examples`, `duplicate`, `invalid` |
| `GET /talk-training/greeting/{en\|te\|hi\|kn}` | Owner, Admin | the greeting of incoming calls in one language: `{language, text (null = none saved), spoken (the whole sentence a caller hears: AI mention and recording notice included), line_language}` |
| `POST /talk-training/greeting/{language}/check` | Owner, Admin | `{text}` -> the same answer for words not saved yet; `422 talk_training_invalid` as for a save; nothing is saved |
| `PUT /talk-training/greeting/{language}` | Owner, second factor | `{text \| null}` -> saves that one greeting; the other languages and every other part stay |
| `POST /talk-training/reset` | Owner, second factor | back to the defaults -> `TalkTrainingOut` |

`TalkTrainingOut`: `{ training: TalkTraining (in force: the saved one, else the defaults), saved: bool, defaults: TalkTraining, rules: [string] (the platform's own rules, always on, not editable: show them read-only), updated_at: ts | null, wording: "draft" }`

`TalkTraining`:
```json
{
  "greeting": { "en": "Namaste! Thanks for calling Lakshmi Silks, I am the AI assistant.", "te": "..." },
  "address": "plain",
  "questions": ["What is the saree for?", "Which colours do you like?", "When do you need it?"],
  "never_say": ["guaranteed", "free delivery"],
  "objections": [{ "hears": "Too costly", "answer": "We have sarees in many ranges; the team can show you options that fit." }],
  "examples": [{ "customer": "Do you have Kanjivaram?", "answer": "Yes, we keep Kanjivaram silks; would you like to visit or see photos?" }]
}
```
- `greeting`: per language (`en te hi kn ta ml`), 2 to 200 characters each, optional. The placeholders `{customer} {assistant} {business} {agent_role}` are replaced (a name nobody knows is left out); nothing else may stand in braces. **It is the ONE greeting (13 Nov 2026):** the old Settings > AI assistant opening line is retired; its text was copied here once (migration `20261231530000`) and `GET /talk-training` shows an old line in a language that has no greeting. A campaign's own opening line still wins for that campaign. **The assistant always says it is an AI**: a greeting without the word "AI" is followed by the standard opening, which says it.
- `address`: `plain` (default: the first name at most once, **never "sir / madam"**), `sir_madam`, `garu` (Telugu), `ji` (Hindi).
- `questions`: at most 8, 2 to 160 characters: what to find out, one at a time, in this order. Defaults per business type (sarees, building materials, school; others: generic).
- `never_say`: at most 20 phrases, 2 to 80 characters, no duplicates. **A hard rule enforced by code**: every line the assistant is about to speak is checked (case, spaces and punctuation don't matter, whole words); a line that holds one is not spoken, a short "let me check with the team" is said instead. Defaults: "guaranteed", "100% sure", "best price in the market".
- `objections`: at most 8 `{hears, answer}`; `examples`: at most 5 `{customer, answer}` (the Owner's good answers, used for tone and length only). Answers, examples and greetings **never state an amount, a percentage or a promise** (`price_or_promise`).
- Tone, language, discount limit and handover stay in `GET/PUT /ai-assistant` (unchanged).

Not yet: the practice call with "What I'd change" (next part), recorded example answers (typed only for now).

## App v4 additions (6 Nov 2026)

### "Say it like this": `say_like`
- **Shape:** a list in the training document (GET/PUT `/talk-training`), at most 20 items: `[{"say": "pattu cheera", "instead_of": "silk saree"}, {"say": "మా షాప్", "instead_of": null}]`.
- **Fields:** `say` is 2–80 characters and never a price or a promise; `instead_of` is optional (2–80 characters).
- **Errors:** on PUT, 422 `talk_training_invalid` with `reason`:
  - `too_many_say_like` for more than 20 items;
  - `duplicate` for the same `say` twice (case ignored);
  - `price_or_promise`.
- **In the call prompt:** "SAY IT LIKE THIS, the business's own words …", one line per item. This is the text to show in the prompt preview.
- `never_say` is unchanged: in the prompt, and enforced by code on every spoken line.

### Practice calls in text: `POST /talk-training/practice` (Owner, Admin)
- **Request:** `{"language": "te", "turns": [{"who": "customer" | "assistant", "text": "…"}], "training": <optional unsaved training document>}`.
  - 1–20 turns, each 1–400 characters.
  - The LAST turn must be the customer's; otherwise 422 `validation_error`.
- **Response:** `{"reply": "…", "ended": false, "handover": false, "simulated": true}`. Send the next request with the reply appended as an `assistant` turn.
- **Same as a real call:** the same call prompt, honesty, stop and hand-over rules. A "bye" is answered with the fixed closing line and `ended: true`.
- **Draft training:** `training` lets the owner try unsaved changes. Without it, the saved training (or the defaults) is used.
- **With any AI employee** (25 Dec 2026, `EMPLOYEE_COPY`): optional `employee_id` = that employee answers with its own name, job, tone, price rules and "never say" words, on the shared facts of the business; a copy of the main assistant also with its own rules, a man with a man's words. An employee with languages of its own answers only in those. It answers outside its working hours too: this is practice.
  - The answer then carries `employee_id` (who gave it). Without that key the main assistant answered: no id sent, the main one's id, or the switch off (the id is then ignored and the body is the one of before).
  - 404 `not_found`: not an employee of this business (another business's looks the same). 409 `practice_employee_off`: it is switched off. 503 `practice_unavailable`: it could not be read. Never the main assistant in its place.
  - "Teach this" saves into the shared knowledge: it changes the answers of ALL employees. The panel says so when there is more than one.
- **Nothing is stored or sent, and there is no voice.**
- **Errors:** 503 `practice_unavailable` when no model is configured or it did not answer; 429 `practice_busy` past 120 turns an hour in a workspace.

### A first draft from one sentence: `POST /talk-training/draft` (Owner, Admin) (C15, 13 Nov 2026)
Body `{description, language}` (`description` 3 to 400 characters: what the business is and how the Owner likes to talk; `language` one of `en te hi kn ta ml mr`, default `en`). Answer `{training, source, dropped, saved: false, wording: "draft"}`:
`training` is a complete `TalkTraining` to show for review, `source` is `ai` (the model wrote it) or `template` (no model answered: the pack's defaults), `dropped` counts the pieces of the model's answer that broke a rule (a price, an amount, a percentage, a promise, an unknown placeholder, a repeat, a list over its limit): they are dropped, never repaired. **Nothing is saved**: the screen shows the draft, the Owner changes it, `PUT /talk-training` saves it (Owner, second factor). 429 `draft_busy` after 20 drafts an hour per workspace. The model's text is only read as JSON data and checked by the same rules as a saved training.

## Practice call by voice (app v4 [C1], 6 Nov 2026)

The same Live talk socket, `wss://<api>/v1/tenants/{t}/voice-chat`, with a new mode.
- **Start:** `{"type": "start", "access_token": "…", "language": "te", "mode": "practice_call"}`.
- **Who:** Owner and Admin. Anyone else gets close code 4403 (`forbidden`).
- **What the person hears:** the phone assistant exactly as a caller would.
  - It uses the call's prompt with the workspace's saved training ("Never say", "Say it like this").
  - It opens with the inbound opening line (it says it's an AI).
  - The recogniser is set to the chosen language.
  - A "bye" ends it, as on a call.
- **Voice:** Sarvam only. Cartesia is kept for real test calls.
- **Nothing is stored:** no conversation, no call row.
- **Limits:** it counts against the workspace's Live talk time like any session.
- **The rest of the protocol** (audio frames, `ready`, captions, `end`) is the same as Live talk.

## On a phone call: which greeting is spoken (10 Nov 2026)
A call opens with the **saved `greeting` of the call's language** (the line's language: `TELEPHONY_INBOUND_LANGUAGE`, Telugu on staging), with `{business}` and `{assistant}` filled (the assistant's name from Settings, else "Priya"). Pinned by `tests/test_tg_phone_greeting.py`.
- A greeting is spoken **exactly as written** when its **first sentence** says it is an AI (a salutation such as "Namaste!" belongs to the sentence after it). If the AI mention comes later ("Namaste! Thanks for calling X. I am Priya, the AI assistant."), the standard first sentence goes **before** it, so the caller hears the mention twice. Put "AI" in the first sentence.
- No greeting saved for that language (or none at all, or the training cannot be read): the **standard opening** of the language (`INBOUND_OPENING` in `app/telephony/persona.py`). The greeting of another language is never spoken.
- The **opening line** card in Settings > AI assistant is used by the browser voice and the previews, **not** by phone calls: phone calls read this greeting only.


## "Introduce as" (11 Nov 2026, C1; built on branch `c1/outbound-frame`, staging only, not deployed)
A new optional field of the Talk training document: `introduce_as: { "kind": "business" | "owner" | "custom", "text": string | null }`. Default `{ "kind": "business", "text": null }` (the assistant introduces itself as the AI assistant of the business).
* `owner`: `text` is the owner's name (letters only, 2 to 40 characters): "Hello, this is Gowtham's AI assistant."
* `custom`: `text` is the Owner's own words (8 to 60 characters), e.g. "Gowtham's AI assistant".
* Rules, answered with `422 validation_error` and `fields: ["introduce_as"]` (reason words in `message`): the phrase must say **"AI assistant"** (Latin letters or the language's own script); no digit of any script; no link or e-mail address; no braces; never the words human / person (or their equivalents). `business` takes no text.
* Where it applies: the Owner's own **test call** (also `introduce_as` on `POST /calls/place`, same shape, the Owner's per-call choice; without it the saved setting). **Not** on inbound calls yet, and **not** on Lead Desk calls to customers: they keep the business name until the owner says the lawyer agreed otherwise. Written out for Telugu and English; other languages keep the business form. It is never read from a call goal.
* The form should show the rules in words, a live preview ("Hello, this is Gowtham's AI assistant."), and the note that Lead Desk calls keep the business name for now.
