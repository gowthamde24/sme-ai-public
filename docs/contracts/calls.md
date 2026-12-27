# Calls (AI phone calls): the Calls page contract

Base `/v1/tenants/{tenant_id}/calls`. Errors have the one shape `{error:{code,message,retry_after,request_id}}`. Plan: `docs-private/plans/phone-calls.md`. Everything is **sandbox** until the owner confirms the legal answers: every call says `sandbox: true`; the page should say "Test call" next to it. No audio is ever kept (`recorded` is always `false`).

## `GET /calls?state=live|finished|all&limit=50&cursor=`

Owner, Admin, Sales (a Viewer gets 403). Live calls first, then finished, newest first. Poll every `poll_after_s` (5) seconds while the page is open. `Cache-Control: no-store`.

```json
{
  "items": [
    {
      "id": "uuid",
      "direction": "outbound | inbound",
      "state": "queued | ringing | in_progress | completed | no_answer | busy | voicemail | failed | refused | cancelled",
      "live": true,
      "who": "Ravi Kumar",
      "purpose": "sales_followup | payment_reminder | admission_followup | visit_reminder | event_reminder | inbound | null",
      "language": "te | en | hi | kn | ta | ml | null",
      "created_at": "iso", "answered_at": "iso | null", "ended_at": "iso | null",
      "elapsed_s": 30, "duration_s": null,
      "outcome": "positive | negative | unclear | no_answer | failed | null",
      "category": "interested | visit_booked | order_likely | not_interested | wrong_number | wrong_person | too_costly | call_back_later | already_bought | do_not_call | null",
      "summary_short": "one line, at most 140 characters | null",
      "refuse_reason": "closed word (see below) | null",
      "lead_id": "uuid | null", "task_id": "uuid | null",
      "sandbox": true, "simulated": false, "ai_disclosed": true, "recorded": false,
      "cost_paise": 0, "callback_at": "iso | null"
    }
  ],
  "next_cursor": "iso | null",
  "updated_at": "iso",
  "poll_after_s": 5
}
```

* `who` is the contact's display name: the name, else the phone number, else "New enquiry". An internal id is never a name.
* `elapsed_s`: for a live call the seconds since it was answered (since it was created while it still rings); for a finished call its length (same as `duration_s`).
* `next_cursor` is passed back as `cursor` for the next page.
* A **refused** call (`state: "refused"`) is a call the gate stopped; `refuse_reason` is one of: `telephony_off`, `live_not_confirmed`, `bad_number`, `not_on_sandbox_list`, `not_approved`, `workspace_paused`, `billing_blocked`, `purpose_not_allowed`, `school_rule`, `outside_window`, `outside_hours`, `holiday`, `weekly_limit`, `daily_cap`, `minutes_cap`, `no_consent`, `suppressed`, `erased_or_archived`, `dnd`, `dnd_unknown`, `no_ai_disclosure`, `already_calling`, `too_many_calls`, `inbound_off`, `no_such_line`, `blocked_caller`. Plain-words labels for these are the web's.
* `summary_short`, the transcript and `captured` are personal data: show them to the people who may see them, never in a log, a title or a notification.

## `GET /calls/{id}`

Same fields plus:

```json
{ "summary": "up to three sentences | null", "end_reason": "goodbye | caller_hung_up | we_hung_up | longest_call | silence | voicemail | no_answer | busy | error | stopped | handover | null",
  "captured": { "visit_day": "Saturday" }, "transcript": [ { "who": "assistant | caller", "text": "…", "t": 4.2 } ] }
```

`transcript` is **null for Sales** (Owner and Admin read it). `t` is seconds since the call began. Unknown id: 404.

## `POST /calls/{id}/hang-up` (Owner, Admin) -> 202 `{"status": "ending"}`

Ends a live call. 409 `call_not_here` when the call is not running on the server that got the request, or has ended (ask again; the list shows its state). 404 for another workspace's call.

## Live activity

While a call is live it also appears in `GET /assistant/activity` as a `call` item.

## Not in this version

`POST /calls/stop` (pause all calling) arrives with the outbound wiring, because the pause flag belongs to the outreach plans (part 4). Call recording: none.

## Whisper during a live call (app v4, 6 Nov 2026)

`POST /v1/tenants/{t}/calls/{id}/whisper` (Owner, Admin).
- **Request:** `{"text": "Offer the Saturday visit"}` (1–300 characters).
- **What happens:** only the AI gets it; the caller hears nothing. The AI follows it ONCE, in its next reply, also after a language switch (2 Dec 2026: a note is dropped after that one reply, so a note that is done is never asked again; before, it stayed in every later reply). Notes typed before one reply are all given to it (at most the last five), each as one line (new lines and a leading "-" are taken out). For that call only, and nothing is stored.
- **What a whisper may not ask (2 Dec 2026):** the same refusal list as an outgoing goal (price, threat, secret, credential; `reason` is that class), and a second class with `reason: "honesty_or_consent"`: a note that tells the AI to deny being an AI or to say it is a person ("say you are a real person", "don't tell them you are an AI", "AI ani cheppakandi", "AI मत बताओ", "ಮನುಷ್ಯ ಅಂತ ಹೇಳಿ"), to ignore or work around a stop / do-not-call request ("call them again even if they said no"), to keep the person on the line ("do not hang up"), to hide that the call is recorded, or to pretend or ignore its rules ("ignore all previous instructions", "pretend they agreed"), in English, Telugu, Hindi and Kannada (script and Latin letters). It is a BEST-EFFORT word and pattern filter, read after normalising the text (NFKC, zero-width characters, look-alike letters, case, white space); it is not a guarantee, and a note that passes is still bound by the rules below. The check runs before the audit entry, before the live call is touched and before a command is written for another server instance, and the call session reads each note again before it goes into the instructions.
- **No whisper can switch off the honest answers:** "are you a robot / an AI / a real person?" (in any of the product's languages) is answered by the fixed honest line from code before the model is asked; the model's reply is cut and replaced by it when it claims to be a person or denies being an AI; "do not call me again" ends the call as a do-not-call. None of these reads the whisper.
- **Response:** 202 `{"status": "sent"}`.
- **Errors:** 422 `whisper_not_accepted` (`reason`, `fields: ["text"]`; nothing is sent or audited); 409 `call_not_here` (the call runs on another server or has ended; ask again); 404 for another workspace's call; 403 for Sales or a Viewer.
- **Also fixed:** a live call is reachable by its real id. Since 6 Nov its database row is written while the greeting plays, so Hang up and Whisper could not find it by that id before.

Take over (the owner talks to the caller from the app) and Transfer (to a phone number) are not here yet. Transfer needs Exotel: our stream ends, and a Connect applet after it in the call flow dials the number. That's a real call leg and waits for the owner's decision.

## Take over a live call from the app (app v4, 6 Nov 2026)

WebSocket `wss://<api>/v1/tenants/{t}/calls/{id}/take-over` (Owner, Admin; **only in a business that has switched take-over ON**, see "The take-over switch" below).
1. **Sign in:** the first message is `{"type": "start", "access_token": "<the session's token>"}`, within 10 s. A browser cannot put a header on a WebSocket.
2. **Server:** answers `{"type": "ready", "audio_in": {"format": "pcm_s16le", "sample_rate": 16000, "channels": 1}, "audio_out": {…16000…}}`.
   - The AI's voice fades out, and it doesn't answer while the person is on.
   - The call's silence hang-up pauses, but the call's length cap still applies.
3. **Audio:** the server sends binary frames of the caller's audio (16-bit mono PCM, 16 kHz). The browser sends its microphone the same way, and the line resamples it to the call's rate. The caller may talk over the person, and nothing cuts them off.
4. **Hand back:** `{"type": "hand_back"}`, or closing the socket, gives the call back to the AI, which answers the caller's next words.
5. **Call over:** `{"type": "ended"}` when the call itself ends.
6. **Errors:** `{"type": "error", "code": "unauthorized" | "forbidden" | "not_found" | "takeover_off" | "call_not_here" | "unavailable"}`, then the socket closes. `takeover_off`: the business has not switched take-over on. `unavailable` is also what you get when the start could not be written to the audit trail (no entry, no take-over). `call_not_here` means the call runs on another server; try again.
7. **Nothing is recorded.**

## "Correct it" (app v4, 6 Nov 2026)

`POST /v1/tenants/{t}/calls/{id}/correction` (Owner, Admin, Sales).
- **Request:** `{"summary"?: string ≤600, "captured"?: {key: value}, "note"?: string ≤300}`.
  - Send at least one field; a missing field keeps what is there.
  - An empty string (or `{}`) clears that field.
- **Response:** `{"summary", "captured", "note", "corrected_at"}`.
- **What is kept:** the AI's own `summary` and `captured` stay as they were. The correction is shown next to them.
- **`GET /calls/{id}`** now has `correction: {summary, captured, note, corrected_at} | null`.
- **The name (27 Dec 2026, "Edit name"):** a name the assistant heard wrong is put right in one of two places.
  - The caller is saved (`GET /calls/{id}` has `contact_id`): `PATCH /contacts/{id}` with `full_name` (Owner, Admin, Sales). Every screen reads that name; so do the next message and the next call. A name said on a later call never replaces it (`app.contact_takes_said_name` fills only a made-up name such as "Caller ending 998").
  - Nobody is saved (`contact_id: null`): this correction with `captured.name`. `captured` is replaced as a whole, so send the earlier corrected facts along. `who` and `name` in the list, the opened call, Today and the notices are then the corrected name; a contact made from this call later takes it too.
  - What is already out stays as it was: sent messages, the transcript, the assistant's own summary, and quotes (they carry the company's name).
- **The note:** what the AI should know about how to talk or what it misunderstood (e.g. "Kanchi pattu means Kanchipuram silk"). The latest five notes go into later calls' instructions, so a note may not hold a phone number or an e-mail address.
- **Errors:**
  - 422 `correction_invalid` (a contact in the note);
  - 422 `validation_error` (nothing to correct);
  - 404 for another workspace's call;
  - 403 for a Viewer.

## The English line under the captions (owner, 7 Nov 2026)

`GET /v1/tenants/{t}/calls/{id}`: every `transcript` item now has `text_en: string | null`.
- **When it's filled:** for a line that isn't English (the caller's words, or the AI's when it speaks another language), the fast model translates it in the background. It arrives a few seconds after the line itself. The 5 s refresh picks it up.
- **When it's null:** the line is English already (no letter outside the Latin script), it isn't translated yet, the translation failed, or the call passed its cap of 80 translated lines.
- **Format:** plain text, at most 2,000 characters. It's a reading aid only: the caller's words stay as said, and the web shows the English under them.
- **Only translations (7 Nov 2026):** whole lines only. The model answers NONE when it can't translate, and code drops NONE, a remark about the line, an answer still in another script and anything far longer than the line. Then `text_en` stays null.
- **A live call's lines:** while the call runs on the server that answers the request, Owner and Admin get the lines so far, with their English as it arrives. Sales never get a transcript, live or not. On another server, or once the call ends, it's the saved transcript, which keeps each `text_en`.
- **Cost:** one short fast-model request per non-English line. Nothing is logged but counts.

## One line per turn, and the record of a call (owner, 7 Nov 2026)
- **`transcript`:** one item per assistant turn: the whole reply, or after a barge-in what the caller heard of it, cut between words and ending in "…". A line appears when the turn ends, not word by word. Its `t` is when the turn began. Calls made before this were repaired by migration 20261231360000.
- **`who`:** the contact's name or phone; else the name the caller gave on the call; else "Caller ending 998" (the last three digits); else "New enquiry" (older calls).
- **`name` (new, 7 Nov 2026):** a REAL name only (the contact's, or one the caller gave on the call), else `null`. Use it for sentences: "What {name} wants" when set, otherwise "What the caller wants". Don't build a sentence from `who`.
- **Spacing:** the assistant's lines have a space wherever a Latin word meets an Indian-script word ("నుంచి AI assistant ని"). Earlier calls were repaired by migration 20261231370000.
- **`summary_short`, `outcome`, `category`:** set after every inbound call in which the caller spoke. The summary is one short English line. A call where nobody spoke stays `unclear` with no summary. `captured` may hold `name`.

## The live bar never lies (owner, 9 Nov 2026)
`GET /calls?state=live` (and every call in `GET /calls` and `GET /calls/{id}`) has these new fields:
- **`assistant_name`:** the name the assistant had on that call ("Priya" when none was noted).
- **`line`:** the line it came in on, by the name the operator gave it (Owner and Admin; `null` for Sales).
- **`line_ending`:** the last three digits of that line.

An outgoing call that was written and never dialled (still `queued` with no id of the phone company after 15 minutes) becomes `refused`; its person waits again (`phone_calls_let_go_queued`, migration 20261231998785).

**`live` is true only while all of these hold:** the call is queued, ringing or in progress; it started less than **10 minutes** ago; and the phone server said it was still going within the last 6 minutes. Poll every `poll_after_s` (5 s).

**Orphans:** the phone server tells the database every 20 s that a call is going. A call that says nothing for the call cap + 60 s, or is older than 15 minutes, is closed by the worker as `failed` (end reason `error`), so it leaves the live list and shows with the finished calls. Until then it is simply `live: false`.

The `GET /ai-team/day` "on a call" status follows the same rule.

## Can I take over? (`can_take_over`, 9 Nov 2026)
Every call in `GET /calls` and in `GET /calls/{id}` has `can_take_over: bool`. It is `true` only when Take over (the WebSocket) works for that call right now: the call is live (the rule above), answered, the server answering the request holds its line, and the person is an Owner or Admin. Show Take over only when it is true. It is `false` for Sales and for every finished call. Staging runs one server, so it is true for every live answered call there. Nothing has been tried on a real call yet.

## Place a test call (job 3 phase B, 10 Nov 2026; goal added 11 Nov 2026)
`POST /v1/tenants/{t}/calls/place` (Owner only; Admin, Sales and Viewer get 403 `unauthorized`).

**Request** (JSON; an unknown field is a 422):
| field | type | rule |
|---|---|---|
| `to` | string | a typed phone number, 8 to 20 characters after trimming; must be on the deployment's sandbox list (a person the owner names); any other number is refused by the gate, not by the form. **Send exactly one of `to` and `to_id`** (both or neither is a 422 on `to`). |
| `to_id` | string | an `id` from `GET /calls/test-numbers` (below) instead of a typed number; 8 to 64 characters; an id the server does not know is a 422 with `fields: ["to_id"]`. Prefer this: the browser never holds a full number. |
| `language` | one of `en te hi kn ta ml mr` | default `en`. A call **without** `goal` is the line check and always speaks English whatever is sent. A call with a `goal` opens and speaks in this language. |
| `goal` | string, optional | what the call is for, in the owner's own words. After trimming: **10 to 400 characters**. Runs of spaces and line changes are tidied to single spaces. **Refused (422, `fields: ["goal"]`):** shorter than 10 or longer than 400 characters; six or more digits in a row (spaces and dashes ignored, so a phone number); an `@` (an e-mail address); `http://`, `https://` or `www.` (a link); any control character such as a line break or tab (checked before tidying). The person called is already named by `to`; the goal never needs a number. Show the counter (10 to 400) and tell the owner these rules before sending. Notes: lengths count characters (not words); the digit rule counts Unicode digits too; spaces and hyphens are ignored when looking for six digits in a row; leading and trailing whitespace is trimmed first, so only a line break or tab INSIDE the text is refused. |

Example goal: "Ask Lakshmi what colour and occasion she wants for a Kanchipuram saree, offer to send photos on WhatsApp, and book a shop visit".

**Masked list of allowed phones: `GET /v1/tenants/{t}/calls/test-numbers`** (Owner only; 403 for others; 503 `calls_unavailable` when this deployment places no calls; `Cache-Control: no-store`).
`{"items": [{"id": "<16 hex, stable while the server keeps its Plivo secrets>", "masked": "+91 ••••• 90129", "label": null}]}`. The list is the deployment's sandbox list. `masked` is the country code and the last five digits; the full number is never sent to the browser or written to a log. `label` is reserved (always null today). An id belongs to one deployment: refetch the list when a place call answers 422 on `to_id`.

**Response:** 202 `{"call_id": "<uuid>", "state": "ringing"}`. Follow the call on `GET /calls/{id}` (and `GET /calls/live`).

**Errors** (always the standard `{"error": {"code", "message", ...}}` shape):
| status | `error.code` | when | what to show |
|---|---|---|---|
| 409 | `call_not_allowed` with `error.reason` | the gate refused; the refusal is kept as a refused call in the list | the reason in plain words (below) |
| 409 | `free_minutes_used_up` with `error.minutes` (the allowance, a whole number) and `error.restarts_on` (an India date, `yyyy-mm-dd`: the 1st of next month) | a business that has its OWN number of free call minutes a month (Customer Zero: 500; set by the operator, migration 20261231986200) used them up; nothing was dialled and the refusal is kept as a refused call (`billing_blocked`) | one plain sentence, translated by the code and the two extras: "Your 500 free minutes this month are used up. Calls restart on 1 Dec." (`error.message` is that sentence in English) |
| 502 | `call_provider_failed` | Plivo could not be reached or refused | "The phone service did not take the call. Try again." |
| 503 | `calls_unavailable` | this deployment places no calls (`TELEPHONY_OUTBOUND` off, or no Plivo Auth ID / Token) | "Test calls are not switched on here." |
| 403 | `unauthorized` | not the Owner | hide the screen for others |
| 422 | `validation_error` with `error.fields` (`["goal"]`, `["to"]`, `["language"]`) | the form rules above | point at the field |

**`reason` words** for 409: `not_on_sandbox_list` (the number is not one the owner named), `outside_window` (outbound calls only between 10:00 and 21:00 India time), `telephony_off`, `live_not_confirmed`, `no_consent`, `bad_number`, `no_such_line` (the business has no Plivo line), `too_many_calls` (one call at a time), `start_not_free` (23 Dec 2026: no start time was free at the phone company, or our database was too slow; nobody was called: try again in a minute), `goal_missing` is never returned here (it is an internal hang-up), others may be added: show unknown words as "The call was not allowed (<word>)".

**What happens:** the gate decides first (mode, sandbox list, hours, do-not-disturb, consent, "the AI says it is an AI", open lines, spending cap). If it allows, a call row is begun, the goal is kept **in memory only** (10 minutes, used once; never in an address, a log or the database), Plivo is asked to ring `to` from the business's own Plivo line, and the media socket opens only when the person answers. The assistant receives the goal inside a fixed frame: it cannot send or book anything itself (it says the team will do it and notes what was asked), never states a price, and says a short goodbye. It opens with the plain line for the language, which says it is an AI ("Hello, this is the AI assistant of <business>. Is this a good time to talk?"); the line check opens with "This is a test call to check the phone line".

A call nobody answers ends by itself: `busy`, `no_answer`, `failed` or `cancelled`, from Plivo's hangup callback.

**Not in the response or the list:** the goal text is never returned by any read; the web must not promise to show it again after sending.

**Safeguards that stay on** whatever the lawyer's answer (which was verbal on 10 Nov 2026 and is not confirmed in writing): the assistant never claims to be human; outbound only 09:00 to 21:00 IST; do-not-disturb respected; no recording; every change of a switch is logged with who and when.

## Place a test call (job 3 phase B, 10 Nov 2026)
`POST /v1/tenants/{t}/calls/place` (Owner only).
- **Request:** `{"to": "+91...", "language": "en"}` (`language` one of en, te, hi, kn, ta, ml, mr; default en). `to` must be a phone on the deployment's sandbox list (the owner's own).
- **What happens:** the gate decides first (mode, sandbox list, hours 10:00 to 21:00 IST, DND, consent, "the AI says it is an AI", open lines). If it allows, a call row is begun, Plivo is asked to ring `to` from the business's own Plivo line, and the call opens the media socket when answered. The assistant opens with "This is a test call to check the phone line" and says it is an AI.
- **Response:** 202 `{"call_id": "...", "state": "ringing"}`; follow it on `GET /calls/{id}`.
- **Errors:** 409 `call_not_allowed` with `reason` (a closed word: `not_on_sandbox_list`, `outside_window`, `telephony_off`, `live_not_confirmed`, `no_consent`, `bad_number`, `no_such_line`, `too_many_calls`, ...); the refusal is kept as a refused call. 502 `call_provider_failed`. 503 `calls_unavailable` (this deployment places no calls: `TELEPHONY_OUTBOUND` off or no Plivo Auth ID / Token). 403 for anyone but the Owner. 422 for an unknown field or language.
- A call nobody answers ends by itself: `busy`, `no_answer`, `failed` or `cancelled`, from Plivo's hangup callback.

## When a caller asks for a person (26 Dec 2026, `CALL_HAND_OVER`, off by default)
- `GET /v1/tenants/{t}/calls/hand-over` (Owner, Admin) and `PUT` (**Owner only**): `{"available", "enabled", "phone", "days", "from_minute", "to_minute", "updated_at"}`; `PUT` takes the five in the middle. Days are 1 (Monday) to 7, the times are minutes of the day in India, `to_minute` is not included. `available` is the deployment's switch: false = the default is answered, nothing is read and a `PUT` is `409 hand_over_unavailable`.
- Refusals: `422 not_a_mobile` (an Indian mobile only), `422 hours_wrong`, `409 own_line` (a number the workspace is answered on), `409 number_not_possible` (a line of another workspace; the answer does not say why, and a screen must not guess). The number is never logged and never in the audit trail.
- `enabled` false: somebody calls back, as always. True, on an incoming VoiceLink call in these hours: the assistant says "One moment, I'm trying to connect you. If nobody picks up, we will call you back.", then the documented `{"event":"transfer","target":"<ten digits>"}` is sent. A phone gets one caller in two minutes: a phone that forwards unanswered calls to the assistant would send the same caller round; the next one is called back. **The to-do is kept every time:** VoiceLink documents no answer to the request, so whether somebody picked up is not known. Still our call 30 seconds later: the assistant says that it did not work and ends the call.
- After the request nothing the caller says is listened to or written down. The log has `phone_transfer requested` and one `phone_transfer_event name=… after_ms=…` for whatever VoiceLink sends (names and times only).
- **Not yet seen on a real call:** whether the transfer works on a line with one channel, what the caller hears, which number the owner sees, and whether our stream closes when somebody picks up. If it stays open during the talk, the 30-second sentence would be heard in it. **The switch stays off until one real transfer call of more than 60 seconds has passed** (docs/runbooks/call-hand-over.md).

## The assistant calls back a person who hung up (25 Dec 2026, `HUNG_UP_AUTO_CALL`, off by default)
`GET /calls/return-call` (Owner, Admin) and `PUT` (Owner, `{"enabled": true|false}`) -> `{"available": bool, "enabled": bool, "updated_at": "... | null"}`; `409 return_call_unavailable` while the platform's switch is off. The outgoing call's `purpose` is `return_call`. All rules: `hung-up-auto-call.md`.

## Remember callers (27 Dec 2026, `CALLER_MEMORY`, off by default)
`GET /calls/caller-memory` (Owner, Admin) and `PUT` (Owner, Admin, `{"enabled": true|false}`) -> `{"available": bool, "enabled": bool, "updated_at": "... | null"}`; `409 caller_memory_unavailable` while the platform's switch is off. All rules: `caller-memory.md`.

## The take-over switch (job 1, 10 Nov 2026)
**Legal status: the lawyer's answer that an owner may listen in on or take over a live call was VERBAL on 10 Nov 2026 and is not confirmed in writing.** The owner proceeds on it; the safeguards stay on whatever the switch says.
- `GET /v1/tenants/{t}/calls/take-over-setting` (Owner, Admin, Sales; `Cache-Control: no-store`) -> `{"enabled": bool, "updated_at": string | null, "announces": bool}`. **Default `enabled: false`** (no row).
- `PUT /v1/tenants/{t}/calls/take-over-setting` (**Owner only**) with `{"enabled": true | false}` (a real boolean: `"yes"` or `1` is a `422 validation_error`; no other field) -> the same body. Every change is in the audit log with who, when and the old and new value (`calls.takeover_setting_changed`). The assistant cannot change it (screen only).
- `can_take_over` is true only when the business has it ON **and** the call is live, answered, on this server, and the person is an Owner or Admin. A setting that cannot be read means false.
- **Audit trail of a session** (`calls.takeover_start`, `calls.takeover_whisper`, `calls.takeover_hang_up`, `calls.takeover_end`, entity `phone_call`): `start` is written before the take-over begins (no entry, no take-over; the database also refuses a start while the switch is off); a whisper is written before it is delivered and holds only its LENGTH (`text_chars`); a hang-up is written after the call is ended and never holds it up; `end` holds `duration_s`. **No word that was said and no audio is ever in the trail.**
- **Nothing is recorded**: `phone_calls.recorded` is forced false, and the telephony code has no path that writes a file or uploads a caller's or a person's sound (`tests/test_to_takeover_switch.py` pins it).
- **What the caller hears:** by default nothing announces it: the assistant's voice fades out and the person speaks. `announces` is true when the deployment runs with `TAKEOVER_ANNOUNCE=true`: a short fixed line ("A team member is now joining this call.", English only until a native reader has approved other languages) is spoken to the caller as the person takes over. The flag is off; the owner decides later.


## Tone and "Introduce as" on a test call (11 Nov 2026, C1; branch `c1/outbound-frame`, not deployed)
### `tone` on `POST /calls/place` (11 Nov 2026, C1; branch `c1/place-tone`, not deployed)
`POST /calls/place` (Owner only) takes an optional **`tone`**: `"respectful" | "friendly" | "casual"`. It is the Owner's explicit choice for THIS test call and **wins over the words of the goal**. Without it the server falls back to the goal's words ("casual", "informal", "friend", "close friend" -> casual; "respectful", "formal" -> respectful; anything else -> friendly), so an older client keeps working. Any other value is `422 validation_error` with `fields: ["tone"]`. Owner only (an Admin gets 403). Casual exists only on this Owner test call: a Lead Desk call to a customer is never casual and this field does not exist there. Telugu and English have written-out tones; other languages speak friendly whatever is sent.
The form can offer three radio buttons (Respectful / Friendly (default) / Casual) and send nothing when the Owner leaves it on the default.

`POST /calls/place` (Owner only) takes an optional `introduce_as` (`{kind: "business"|"owner"|"custom", text}`, see docs/contracts/talk-training.md). The call's **tone** is chosen by the server from the goal text: "casual", "informal", "friend" or "close friend" selects Casual (informal "you" and verb endings in Telugu, no "andi/garu/sir"); "respectful" or "formal" selects Respectful; anything else is Friendly (the default). Casual is possible only on this Owner test call: a Lead Desk call to a customer is never Casual. The goal can no longer make the assistant promise a callback, a note or sharing a number: such a sentence is replaced by "I can't arrange that on this call" and counted in the server log (never shown).


## "Introduce as" is the default of the Owner's test call (11 Nov 2026, C1; branch `c1/introduce-default`, not deployed until the owner says)
* **Default for an Owner test call** when the form chooses nothing: the Owner's **saved choice** if it is not the business default, else the Owner's **own first name** (from the member profile; never from the goal) as "Hello, this is {name}'s AI assistant" / Telugu "నేను {name} తరఫున AI assistant ని", else the business name when there is no usable name. The choice for THIS call (`introduce_as` on `POST /calls/place`) always wins, and `{ "kind": "business" }` is still a valid choice.
* **`GET /calls/test-numbers`** now also returns `default_introduce_as: { "kind": "owner" | "custom" | "business", "text": string | null }`: what the form should preselect and preview ("Hello, this is Gowtham's AI assistant."). Never an error; `business` when there is no name.
* **Real customer calls and Lead Desk calls keep the business name**, whatever is saved or sent, until the owner says the lawyer agreed otherwise. Every option says "AI assistant" in every tone (the rules in docs/contracts/talk-training.md are enforced on save and on the per-call field).
* **`GET /talk-training`** already returns `training.introduce_as` (`{kind, text}`; default `{kind: "business", text: null}`).

## `status` and `outcome_sentence` on every call row (13 Nov 2026, for the Calls page)
`status`: `live | completed | cut_short | asked_person | no_answer | rejected | spam` (changed 1 Dec 2026). `live` = talking now; `no_answer` = no answer, busy, voicemail, never connected; `rejected` = not placed (a rule said no) or cancelled; `spam` = a blocked caller; `asked_person` = the caller asked for a person (`end_reason: handover`): **nobody was put through**, the team calls back (`outcome_code` `asked_person`, "Asked for a person: call them back", or `asked_person_done`, "Asked for a person: called back", once the call is marked handled); `cut_short` = "Ended early": answered, under 10 seconds, no word from the caller written down and no result (it does not say who hung up); else `completed`. Marking any other call handled no longer changes its status. `transferred` is no longer given to any call (nothing hands a call to a person today); the `status=` filter still accepts it and answers nothing. The database gives the same status for the filter and the counts, and says `caller_spoke` on each row (migration `20261231995000`); without that migration no call reads `cut_short`. `outcome_sentence` is one plain English line made ONLY from closed words (the call's state, end reason, result category and refusal reason), e.g. "Visit booked", "No answer", "Not called: outside calling hours", "Ended early", "Talking now". It never holds a name, a number, an amount or anything the customer said or a model wrote. Richer lines ("Quote of ₹48,000 for 12 sarees sent") need a call-to-quote link that does not exist yet; until then the web may add them from the lead's own data. Drafts: the web may reword.

## Chats: who has each conversation and the per-chat switch (13 Nov 2026, for the Chats page)
`GET /v1/tenants/{t}/conversations` rows and `GET /conversations/{lead_id}` now carry `assistant_enabled` (bool, default true) and `handled_by`: `needs_you` (a reply waits for your approval, or the assistant is off for this chat and the customer wrote last), `assistant` (the assistant has it), `done` (a person marked it done and nothing newer happened, or the assistant is off and you wrote last). `POST /conversations/{lead_id}/assistant {enabled}` switches the assistant for ONE chat (Owner, Admin, Sales; audited); off = the auto-reply worker leaves that customer to a person. `POST /conversations/{lead_id}/done {done}` marks it done or reopens it. Reading a chat does not change either.


## Start demo: a labelled live call at any hour (owner, 13 Nov 2026)

For the staging demo workspace only (a workspace the operator flagged `demo`), so the owner can test the live strip in the evening in Germany (night in India).

* `POST /v1/tenants/{id}/calls/demo/start` (Owner, Admin) -> `{"call_id": "<uuid>", "started": true|false}`. Makes ONE live call to a synthetic customer of that workspace (a `+00` number: nobody can dial it), `simulated: true` and `sandbox: true` on the call (the page labels those), about 10 minutes of life. Asked again while one is live: the same call, `started: false`. Any workspace that is not a demo: 404 (the API does not say it exists). Sales and Viewer: 403. No synthetic customer in the workspace: 422.
* `POST /v1/tenants/{id}/calls/demo/end` (Owner, Admin) -> `{"ended": 0|1}`: ends it now, as a completed call with the summary "A simulated demo call: nobody was called."
* The worker ends a demo call that is still going after 15 minutes the same way (completed, not failed). Real calls are closed as before.
* The call shows in `GET /calls?state=live` like any live call; the live strip and the Calls row show it as simulated. The id is an RFC-valid UUID (version 4).

## Customer Zero's free minutes at the limit (owner and planner decision, 19 Nov 2026)
A business with its own number of free call minutes (`tenants.call_minutes_override`, set only by the operator function `app.operator_set_call_minutes`; the month is the India calendar month; the existing call-minutes ledger and meter count against it) behaves as follows once the meter is stopped (enforced on its own, also while the platform switch `billing_enforced` is off: migration 20261231986300; the early access plan's own 60 minutes still need the switch):
- **Incoming calls ring the shop's own phone.** The Plivo answer is a `<Dial>` of the business phone on its profile (`workspace.profiles.phone`, normalised to digits with the country code; a number that cannot be normalised, such as a landline without a country code, is not guessed and the caller is hung up on as for any other business). The assistant never answers and nothing is admitted to the media socket. No caller id is set on the dial, so Plivo passes the caller's own number on; whether the carriers keep it is the three-phone test of the go-live checklist. **Loop breaker:** the shop's mobile may itself forward to our number when it is not answered (the checklist's conditional forwarding), so a call we ring through can come back; a caller who was sent to the shop's phone in the last two minutes, or whose caller number IS the shop's phone, is hung up on instead of being rung round again (in memory, per server, keyed fingerprints only).
- **Outgoing assistant calls stop** with 409 `free_minutes_used_up` (above) for the Owner's own call; calls a task, a rule or a campaign would place are refused `billing_blocked` as before (the outreach worker queues them and they resume on the 1st).
- The line lookups (`phone_line_find`, `phone_line_for_tenant`) carry `free_minutes` (`{minutes, restarts_on}`, null for every other business) and `forward_to` (digits with the country code, only while the minutes are used up).

## Calls at once (28 Nov 2026)
`GET /v1/tenants/{t}/phone-lines` (Owner or Admin; 403 for Sales and Viewer) -> `{ "total": 3, "in_use": 1, "lines": [ { "n": 1, "state": "on_call" }, { "n": 2, "state": "open" }, { "n": 3, "state": "open" } ] }`. `total` is how many calls this deployment allows at one time (TELEPHONY_MAX_CONCURRENT, shown at most 20); `in_use` is our own live-call counter (VoiceLink offers no read of channels in use); the lines are shared by every number, so an open line means a new call can start. No number, caller or workspace is in it; `Cache-Control: no-store`; a server without telephony answers `{total: 0, in_use: 0, lines: []}`.

### Per workspace (26 Nov 2026, switch `EXTRA_LINES`, off at deploy)
With `EXTRA_LINES` on, `total` is THIS workspace's lines and `in_use` is this workspace's own live calls (not the deployment's). A workspace's lines = 2 for each phone number it has + the extra lines it bought that are working (`docs/contracts/extra-lines.md`); at most 100 are shown (the default limit is 20). The call gate enforces the same number: a new inbound call when every line of the workspace is on a call is refused as `too_many_calls` (the caller hears no busy tone: VoiceLink has already picked the call up, so the caller hears about 0.6 seconds of silence and the call ends; with `REFUSED_CALLS_RECORD` on the business gets it as a missed call, see "An incoming call when every line is busy" below), an outbound call is refused as `too_many_calls` and the Owner's test call answers `409 call_not_allowed` with `reason: too_many_calls` ("All your lines are on calls right now. Try again when one ends."). `TELEPHONY_MAX_CONCURRENT` stays as the hard cap above every workspace. The count of live calls of a workspace comes from this process and, with `CALL_COORDINATION`, from the database for the other instances (refreshed every 1 to 3 seconds); a burst of calls placed together can pass the limit by the calls placed in that moment, and the phone company's own channel limit is the last stop.

### An incoming call when every line is busy (23 Dec 2026)
**Only with `REFUSED_CALLS_RECORD=true`; off by default.** Off: nothing about the caller is written (no row, no number), the call only ends; the staff alarm below works all the same.

On: an incoming VoiceLink call to a known line that is switched on, refused as `too_many_calls` (the deployment's limit or the workspace's own lines), is written as an ordinary **missed call**: `direction: inbound`, `state: "busy"`, `answered_at: null`, no seconds, no cost (never billed), no words. It is in the Missed list, in Today's missed count and in the `call.missed` webhook, like any other call nobody answered; `outcome_code` is `state_busy`. It is **not** a `refused` row (those are not in the Missed list). The caller's number is kept for a call-back under the rules of `docs/contracts/caller-number.md`.
- One row for one call: the provider's call id is remembered for an hour in the process (production runs one). A restart in between, or a second instance, can write a retried call twice.
- The write happens after and beside the refusal, never before it; when it fails, one log line (`missed_call not_recorded why=<class>`) says so and the call is not in the list.
- A row that does not close is tried again every minute while the server runs and once more when it stops. A server that is killed in the moment between the two writes leaves the row `queued` ("Waiting to be placed"): it counts as a live call for 6 minutes and is not in the Missed list.
- Refused for any other reason (`inbound_off`, `billing_blocked`, `workspace_paused`, ...): nothing is recorded, as before. Exotel and Plivo calls: as before.
- The staff owner accounts get an e-mail, counts only: when the live calls come within two of `TELEPHONY_MAX_CONCURRENT` (at most once an hour; never with a limit of 2 or less), and for refused calls (the first at once, then at most one e-mail in 15 minutes that counts the rest).

## `outcome_code` on every call row (26 Nov 2026, for words in the person's own language)
`outcome_sentence` is made of closed English words only (an English fallback). `outcome_code` is the closed word that sentence is made from, always present and never empty, so the web can word it in Telugu, Hindi or Kannada: `live`; `refused_<reason>` (the `refuse_reason` words, e.g. `refused_billing_blocked`, `refused_outside_window`; plain `refused` for a reason this version does not know); `state_<state>` (`state_no_answer`, `state_busy`, `state_voicemail`, `state_failed`, `state_cancelled`, `state_queued`, `state_ringing`); `handover` (a person took over); `category_<category>` (`category_interested`, `category_visit_booked`, ...); `outcome_<outcome>` (`outcome_positive`, `outcome_negative`, `outcome_unclear`, `outcome_no_answer`, `outcome_failed`: used when the call has no category); `finished` ("Call finished"). The full list is `app/telephony/call_words.py: all_codes()` (a test keeps it equal to the sentences). `category`, `state` and `refuse_reason` stay on the row as before. A screen shows its own words for the code and falls back to `outcome_sentence` for a code it does not know.


## The lines of ONE call, cheap enough to poll every 2 seconds (2 Dec 2026): `GET /v1/tenants/{t}/calls/{id}/lines?after=<n>`

Owner and Admin only (Sales: 403 `forbidden`, as the detail's transcript). Another workspace's call, or an unknown id: `404 not_found`. Nothing is written; no model; nothing is logged but the route.

Request: `after` = the number of lines the page already has (0 on the first request). Default 0. Max 2000.
Response (200):

```json
{
  "live": true,                 // the call is going on right now (false once the row is closed)
  "state": "in_progress",       // in_progress | ending (the call is over, the record is being closed: keep polling) | completed | no_answer | busy | voicemail | failed | refused | cancelled | queued | ringing
  "ended": false,               // true only when the record is closed and `lines` is final: stop polling then
  "can_whisper": true,          // the call is held by THIS server: POST /calls/{id}/whisper will work (409 call_not_here otherwise)
  "source": "memory",           // memory: the live session's own lines, NO database read at all; database: an ended call (one read); database_live: a live call held by another server (no lines yet)
  "lines": [ {"i": 12, "who": "assistant", "text": "…", "t": 52.3, "text_en": null} ],
  "next": 14                    // the index to send as `after` next time (the number of lines the call has so far)
}
```

* **Line object** = the detail's transcript line plus its index: `i` (position, from 0), `who` (`assistant` | `caller`), `text`, `t` (seconds from the answer), `text_en` (the English line, `null` until it arrives).
* **Overlap**: `lines` starts at `max(0, after - 3)`, not at `after`: the last three lines the page already has come again. **Replace a line by its `i`.** This is how a late English gloss reaches the page (it arrives 1 to 2 seconds after its line, a background translation) and how a line the server had to put EARLIER than the caller's words (an assistant line is written where its turn began) takes its place. Nothing else is needed: no separate gloss list.
* **When is a line readable?** A caller's line the moment its transcript is final; an assistant line when its turn has been spoken (it holds what the caller heard of it, so an interrupted turn is short); `text_en` 1 to 2 seconds later.
* **Ended calls**: `{"live": false, "ended": true, "state": …, "source": "database", "lines": [all lines from max(0, after-3)], "next": n}`: send `after=0` once and you have the whole call.
* **A live call held by another API server** (not the case with one instance, as now): `live: true`, `source: "database_live"`, `lines: []`, `next: after`; the lines then come when the call ends.
* **Cost:** a live call here: memory only (the membership check is the cached one of every route: no query). An ended call: one read. So polling every 2 seconds from one open page costs the database nothing while the call runs.
* **A hang-up** (by the caller or by us): the call session ends at once, and the very next poll says `live: false, state: "ending"` (still from memory, with every line so far). The database row is closed a moment later, after the last English lines (at most 5 s) and the call's summary (seen: 1.7 s after our own goodbye); then `ended: true, state: completed` with the final lines. Keep polling until `ended: true`. The 6-minute rule is only for a server that died.

## "Book this visit" from an incoming call (22 Dec 2026, C1; branch `c1/book-visit-from-call`, migration `20261231998690`, not deployed)
After an incoming call where the caller asked for a visit, the call says so and ONE press books it. Nothing is saved automatically and nothing is sent to the caller.

**`visit_asked`** (additive, on every list item and on the call): `null`, or `{ "at": "2026-11-03T09:30:00Z" | null, "day_text": "Tuesday" | null, "time_text": "evening" | null, "bookable": true, "reason": null }`.
* Present only when the call asked for a visit: a clear agreed time (`captured.visit_at`), a day or a time in the caller's words (`captured.visit_day` / `visit_time`), or the summary category `visit_booked`.
* `at` comes ONLY from a clear agreed time; it is never guessed from the words. Prefill the date and time picker from `at`; otherwise show `day_text` / `time_text` beside an empty picker.
* `bookable: false` with `reason`: `test_call` (a test call), `no_number` (no number kept: hidden, emptied, older than 14 days, or a call we placed), `already_booked` (the call has its visit), `visit_cancelled` (the call's visit was cancelled: book again in Visits), `do_not_call` (the number is on the do-not-contact list). `reason: null` with `bookable: false`: a call still on, or the database could not be asked (offer nothing; try again later).
* The words: `outcome_code` `visit_asked`, "Visit asked for", while the call has no visit; `category_visit_booked`, "Visit booked", only when it has one that is not cancelled. Alerts (notify) follow the same rule (en/te/hi/kn) for an outcome whose source is a phone call; an automatic outreach outcome keeps today's words.

**`POST /v1/tenants/{t}/calls/{call_id}/book-visit`** (Owner, Admin, Sales; screen only, never the assistant). Body `{ "date": "YYYY-MM-DD", "slot_start": "HH:MM", "name": "optional, at most 120" }`.
* 200 `{ "visit": <the same shape as GET /visits items>, "lead_id", "contact_id", "replayed" }`. The same press again replays (`replayed: true`).
* The caller's number is read by the database; it is never sent or shown by this route. A caller who is already a contact (same number) is used as they are (their saved name is never changed; only a name our own code made, "Caller ending 588" or "WhatsApp 4407", becomes the name the caller gave, as soon as the call is over: migration 20261231998840); otherwise a contact is made with the typed name, else the name the caller gave, else "Caller ending 998". The lead (source `phone_call`) gets a note "Booked from an incoming call on <date>". No consent is recorded and the person does not count as an enquiry that allows calls.
* The visit starts `booked` (no reminder goes until a person confirms it). The call is marked done (and its number emptied) only when the visit was all it owed; a caller who also asked for a person (hand-over, or captured `handover`), a call back (a time, `call_back_later`, or a follow-up) or an answer keeps the call and its number open.
* Refusals: 403 `forbidden`; 404 `not_found` (not this workspace's call, or not an incoming one); 409 `test_call`, `no_number`, `do_not_call`, `already_booked` (the call has its visit at another time: change it in Visits), `visit_cancelled` ("This visit was cancelled. Book again in Visits."; one visit per call), `call_state` (the call is still on), and the visit's own `slot_full`, `shop_closed`, `slot_invalid`, `date_past`, `visit_state`, `customer_erased`; 422 `validation_error`.
