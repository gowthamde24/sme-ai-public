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
