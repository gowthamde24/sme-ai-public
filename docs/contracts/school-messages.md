# School messages to parents and students (contract for the web, 30 Dec 2026; DRAFT until C1's A commits land)

What a school or institution sends to parents (or to adult students who write for themselves): what exists, what is new, how a send goes, and what "Simulated" means.
The owner's rules stay word for word: **a child's marks and attendance are never stored; no model reads or writes them; the assistant never talks about them** (ADR 0084 part 5, ADR 0096).

## Kinds

| Kind | How it is made | Audience | Stored | Phone too |
|---|---|---|---|---|
| `fee_due` fee reminder | campaign (exists) | from the fee ledger | the campaign + one outbox message per parent | staff click-to-call list after a step (exists); never an AI call |
| `exam` exam dates | campaign (exists) | all / class / section | campaign + messages | AI call allowed (general information) |
| `event` | campaign (exists) | all / class / section | campaign + messages | AI call allowed |
| `holiday` | campaign (exists) | all / class / section | campaign + messages | AI call allowed |
| `ptm` parent meeting | campaign, **NEW kind** | all / class / section | campaign + messages | AI call allowed |
| `info` short information or homework | campaign, **NEW kind** | a class / section (or all) | campaign + messages | AI call allowed (spoken as written) |
| `marks` | file in the request (exists) | the guardians named in the file | **only the send log** | never |
| `report_ready` progress report ready | file in the request (exists) | the guardians named in the file | **only the send log** | never |
| `absent` absent today, **NEW** | the school ticks children of one class on the screen, one send | their guardians | **only the send log** (no absence row, no date, no history) | never |

### `info` rules
- The school's own words, **no AI** writes or changes them. At most **300 characters**.
- **At most ONE link**, `https://` only, typed by the school (an outside test or form is fine). It is shown **in full** in the preview. Link shorteners are refused (`bit.ly`, `tinyurl.com`, `goo.gl`, `t.co`, `is.gd`, `cutt.ly`, `rb.gy`, `shorturl.at`, ...). `http://` is refused.
- A **warning** (not a refusal) on the preview when the text seems to hold an amount (Rs, ₹, a number with a currency word), marks words (marks, percent, grade, rank, out of) or a child's name from the student list: "This message looks like it names a child or marks: such messages go only through the Marks screen."

## The flow (every kind)
1. Make: the campaign form (kinds above) or the marks / absent screen.
2. Preview: the Owner sees rendered samples per parent (first, longest, three random: the existing campaign rule) or every line (marks / absent). Blocked parents are shown as blocked (stopped, erased, no consent).
3. Approve: **Owner only, with the authenticator** (the database enforces it), bound to exactly what was previewed (a change sends it back to draft).
4. Send: one message per parent.
5. Results: counts by state (`sent` / `simulated` / `waiting` / `blocked` / `failed`), the reasons, replies.

## Simulated (demo businesses only)
- A business marked **demo** (the owner's test businesses) runs the whole flow; the last step is a **simulated sender**: nothing leaves, Meta is never called, nothing is charged or counted.
- The message state is **`simulated`** (new). The web shows it as **"Simulated, nothing was sent"** in the results and the marks / absent log. It is never shown or counted as sent or delivered.
- **No chat bubble**: a simulated message is not a chat (it never reached a parent); it lives only in `workspace.message_simulations` and the results.
- **Every campaign kind** can be tried in a demo business through the one campaign runner (the scheduler visits a demo business with an approved or running campaign even with automatic sending off; it never makes calls for one).
- **Text**: a campaign's simulated message keeps its rendered text (the Owner can read what each parent would get); a **marks / report_ready / absent** one never keeps any text, name, mark or date: only kind, language, parent (contact) and time. Simulated rows are deleted after 30 days.
- Results show **`simulated` as its own number**; exports and the weekly report leave simulated rows out (they are not messages).
- A business that stops being demo keeps its `simulated` rows as `simulated` (never turned into sent).
- A **real** business never reaches the simulated sender. Until real school sending is switched on (`SCHOOL_MESSAGES_REAL`, OFF), it gets **"Not available yet"** with the reason (`school_real_sending_off`), and nothing is queued.

## API (C1 fills in the exact shapes in the A commits)
- Campaigns: as today (`PUT /campaigns/{id}` with `kind`, `POST /campaigns/{id}/preview`, `/approve`, `GET /campaigns/{id}/results`), plus the kinds `ptm` and `info` (built, 998898). `info`: the school's own text, at most 300 characters, at most ONE link and only `https://`, no link shortener, a plain ASCII host (no user part, no port, no punycode), each link counted once (issues `info_too_long`, `info_one_link`, `info_link_https`, `info_link_bad`, `info_link_shortener`; and `info_looks_like_marks` for a note that looks like marks: marks go the special way). The money / promise / complaint checks read the note without its link. A real business: `not_available_yet` (issue, and 409 `not_available_yet` on submit) until the platform flag `school_messages_real` is on. A demo business submitting to Meta: 409 `not_available_yet` (SM709).
- What a demo campaign would have sent: `GET /campaigns/{id}/simulations` (Owner, Admin, Sales): `{items: [{id, kind, contact_id, contact_name, language, text, made_at}]}` (built).
- Audience for a class or section: `PUT /institution/announcements/{campaign_id}/audience` (exists; scope all / programme / group).
- Marks / report ready: `/institution/marks-messages/...` (exists; `docs/contracts/marks-messages.md`). Built: a demo business's send answers `simulated: n` (and `sent: 0`); the log status `simulated`; `GET /institution/marks-messages/batches/{id}/simulations` (Owner, Admin) lists who would have got it, never the words. A real school with real messages off: 409 `not_available_yet` (SM710).
- Absent today: `POST /institution/absent-messages/preview` and `/send` (NEW; the same shape as marks: the ticked student ids and the class in the body, a `batch_id`, the preview's SHA and count; nothing stored but the log).
- Message states: `sent`, `queued`, `needs_approval`, `blocked`, `failed`, **`simulated`**.

## Languages
en, te, hi, kn for every kind (ta only where a reviewed text exists; anything else is refused with `language_not_available`). All texts in `reports/school-messages-30dec.md` for the owner to read before any template goes to Meta.

## The real way (prepared, OFF)
- **Templates**: one Meta **utility** template per kind and language (9 kinds × en/te/hi/kn = 36; marks and report_ready exist as text already).
- **The `info` link**: Meta's dynamic URL **button** has a FIXED base address set when the template is approved; only a suffix at the end varies. A link to any outside site therefore cannot use the button: it goes in the **body as a text variable**. Whether Meta accepts a whole URL in a utility body variable is checked with the first template submission (not done: nothing goes to Meta before the owner has read the wording).
- **Who pays**: Meta charges per delivered utility template (our seed guesses Rs 0.60, unconfirmed); each message counts against the plan's business-initiated message allowance.
- **Consent**: a parent who never wrote to the school and has no recorded consent is blocked (`no_opt_in`): the school records the parent's consent at admission (existing record-consent). STOP from a parent stops everything and can never be lifted (existing). Quiet hours 21:00 to 09:00 (existing). At most 10 messages a day per parent (existing).
- **Marks / absent for real** need a decision first: a real (asynchronous) sender must hold the words until delivered (a short-lived encrypted hold, minutes). Not built.

## Review round 1 (31 Dec 2026)
- **`demo_simulations`** (platform flag, OFF): a demo business simulates only while it is on. It is switched on as the LAST release step, after the API that knows `simulated` is live; until then a demo business behaves as before.
- **Absent today is never stored**: the per-parent lines of an absent batch (and their simulations) live only until the batch is finished (at most 7 days); then only the batch with its counts remains (`workspace.absent_batches`; it still shows in the batch list). The audit gets counts only. Owner and Admin only.
- A business that stops being demo during a ptm / info campaign sends nothing real while real school messages are off (step skipped, reason `not_available`).
- Erasure: a person's simulated messages go with the person, all of them with the workspace.
- Step state `simulated` is in `StepStateOut` (GET /campaigns/{id}/recipients); `SimulationsOut` is in campaigns.ts.

## Real school sending (contract v1, 2 Jan 2027; C1 builds, C2 may build screens now; switch `school_messages_real` stays OFF)
Goal: a real school connects its own WhatsApp, gets its own templates approved on its own account, and sends, without us. Meta charges the school directly; we never show a Meta price.

### 1. Set-up status
`GET /v1/tenants/{t}/institution/school-sending` (Owner, Admin, Sales):
```
{ mode: "demo" | "real",                       // demo = the business is marked demo (simulated only)
  whatsapp: { connected: bool, display_phone: str | null },
  sending: "demo" | "not_available_yet" | "needs_whatsapp" | "needs_template" | "ready",
  parent_languages: ["te", "en"],               // institution_profiles.parent_languages, in the school's order
  default_language: "te",                        // = parent_languages[0]: a parent without a saved language gets this
  kinds: [ { kind: "fee_due", languages: [ { language: "te", status: <template status or "none">, source: "ready" | "own" | null, usable: bool } ] } ] }
```
- **The web reads `usable`, never `status` alone**: usable = approved by Meta AND still a utility template (Meta may make one marketing when it reviews it; the runner never sends that one).
- `default_language` is `parent_languages[0]` even when we have no school templates in it (e.g. Tamil): `kinds[].languages` lists only en/te/hi/kn; parents of another language need the school's choice in the preview (section 6).
`sending`: `demo` for a demo business; `not_available_yet` while the platform switch is off; `needs_whatsapp` no connected account; `needs_template` no approved template for any language of any kind; `ready` otherwise (a single kind may still lack a language: see the preview).

### 2. Languages
- Languages the school's parents use: `institution_profiles.parent_languages` (exists, 1 to 5 codes, the profile screen "Languages parents use"). The first one is the school's default language.
- A parent's own language: the contact's custom answer `preferred_language` (exists, the same codes). None saved = the school's default.
- Codes for school kinds: `en`, `te`, `hi`, `kn`.

### 3. School templates
`GET /v1/tenants/{t}/institution/school-templates` (Owner, Admin):
```
{ items: [ { kind, language, source: "ready" | "own", edited, template_id, name, status, reject_code: str | null, previous_reject_code: str | null, category, usable, body, blanks: ["school", "date", ...] } ] }
```
- `body` has **named blanks**: `{school}`, `{class}`, `{date}`, `{time}`, `{place}`, `{amount}`, `{due_date}`, `{text}` (never `{{1}}`). The server numbers them per language for Meta: the same number means another field in another language, so the web never sees or sends numbers.
- Owner, Admin and Sales may read the list; Owner and Admin change it.
- Key = `kind` + `language` (one row each; `kind` one of `fee_due`, `exam`, `event`, `holiday`, `ptm`, `info`).
- `status`: `none` (no row yet), `draft`, `submitted`, `approved`, `rejected`, `paused`, `disabled` (the existing template words).
- A refusal carries Meta's closed reason code in `reject_code` (`INVALID_FORMAT`, `TAG_CONTENT_MISMATCH`, ...), never Meta's prose (existing rule). The web shows its own sentence per code.
- The ready-made texts are drafts until the owner has read them (`reports/school-templates-2jan.md`).

### 4. Send to WhatsApp for approval
`POST /v1/tenants/{t}/institution/school-templates/submit` (Owner or Admin with the authenticator; without it `confirm: true`, else 422 `confirm_required`), body `{ kind, languages: ["te", "en"], confirm? }`. Meta approves every language on its own, so the answer is one entry per requested language, in the order asked:
```
{ results: [ { language, result: "submitted" | "already" | "failed", code: str | null } ] }
```
- `already`: submitted or approved. A refused, paused or disabled language: `failed` with `needs_new_wording` (the same words would be refused again; use "Change the wording").
- A language the parents don't use: `failed`, `language_not_used`; not one of en/te/hi/kn: `failed`, `language_not_available`. None of the asked languages usable at all: 422 `language_not_used`.
- Something failing on our side for one language: `failed`, `not_saved` or `state_changed`; the other languages still go.
- WhatsApp not connected: 409 `whatsapp_not_connected`, nothing changes.
- Demo business: 409 `not_available_yet` (never reaches Meta).
- Meta slow or down: that language stays `draft`, `result: "failed"`, `code: "meta_unavailable"`; pressing again is safe: Meta holding the same name with the same words counts as submitted, never a second template.
- Approval arrives later through the status sync (exists); the list shows it.

### 5. The school's own template (NOT BUILT YET)
- `GET /v1/tenants/{t}/institution/school-templates/own` (Owner, Admin): the APPROVED templates on the school's account that are not ours: `{ items: [ { name, language, body, blanks: 3 } ] }`.
- `PUT /v1/tenants/{t}/institution/school-templates/own` (Owner or Admin with the authenticator), body `{ kind, language, name, blanks: { "1": "school", "2": "date" } }`. Fields offered: `school`, `class`, `date`, `time`, `place`, `amount`, `due_date`, `text`.
- Refused (422): `own_template_not_approved`, `own_template_language` (the template's language is not `language`), `own_template_blank_missing` (a `{{n}}` without a field), `own_template_blank_unknown` (a field not in the list, or a number the body does not have).
- `DELETE` the same path with `{ kind, language }` goes back to our ready-made one.

### 6. Preview (campaign, every school kind) (NOT BUILT YET)
`POST /campaigns/{id}/preview` answers, in addition to today's fields:
```
languages: [ { language, parents: 41, template: "approved" | "missing", choice: null | "leave_out" | "send_in:en" } ],
skipped:   [ { reason, count } ],        // no_number, stopped, no_opt_in, erased, left_out, no_template, quiet_hours, daily_limit
meta_charges_school: true                 // a sentence, never an amount
```
- A language without an approved template is never switched silently: the campaign is refused (issue `language_choice_needed:<lang>`) until the school chooses.
- The choice: `PUT /campaigns/{id}` with `language_choices: { "kn": "leave_out" | "send_in:en" }` (`send_in` only to a language with an approved template of the same kind). It is part of what the Owner approves: a change sends the campaign back to draft.

### 7. Results (NOT BUILT YET)
`GET /campaigns/{id}/results`: `sent`, `delivered`, `read`, `failed`, `skipped` (with reasons), `simulated`. `delivered` and `read` come from Meta's status callbacks (existing webhook); `failed` carries Meta's closed code.

### 8. Information (`info`) text (NOT BUILT YET)
- `PUT /campaigns/{id}` with `texts: { "en": "...", "te": "..." }`: one text per language the school uses, each at most 300 characters, each with the existing link rules (at most one `https://` link, no shortener). No AI writes or translates it.
- Or `one_language_for_all: "en"`: every parent gets the English text (the school chooses this on purpose; it is shown in the preview).
- A used language without a text and without `one_language_for_all`: issue `info_text_missing:<lang>`.

### Not built now
`marks`, `report_ready`, `absent` for real: marks and attendance are never stored; a separate proposal goes to the planner first.

### 9. Change the wording (a refused or paused ready-made template)
`PUT /v1/tenants/{t}/institution/school-templates/draft` (Owner or Admin), body `{ kind, language, body? }` with **named blanks** (`{school}`, `{date}` ...; no body = our ready-made words). Answers the list row (`usable` included). `edited` is true only when the words differ from ours.
- Refused (422): `template_empty` (also spaces only), `template_too_long` (over 1024 characters), `template_blank_missing`, `template_blank_unknown`, `template_blank_twice` (each blank exactly once), `template_blank_at_edge` (at the start or end, or two side by side), `template_not_clean` (a stray `{` or `}`, an empty line, a control character). Only while the row is none / draft / rejected / paused / disabled; submitted or approved: 409 `template_approved_locked`; 409 `template_name_taken` if a name clash remains.
- A new row takes the first free name (`school_info`, `school_info_v2`, ...): a name the business already uses in that language is skipped.
- Meta sees a new name (`<base>_v2`, `_v3`, ...); the refused row stays as history; the list shows the newest per kind and language. We always ask for `utility`; if Meta makes it `marketing`, the runner does not use it and that language counts as `needs_template`.

### 10. A parent's own language (write side) (NOT BUILT YET)
- `parent_language` (null = the school's language) on the student read/write (`PUT /institution/students/{id}`) and the admission read/write (`PUT /institution/admissions/{id}`); stored on the guardian contact as the custom answer `preferred_language`. Only codes in `parent_languages`; anything else 422 `parent_language_not_used`.
- Student import: optional column `parent_language` (the code, or the language's name in English or its own script). Unknown or not used by the school: the row is imported without a language, with the warning `language_unknown`.
- Preview: `no_language_saved: n` (they are also counted under the default language in `languages[].parents`).
