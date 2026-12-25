# The assistant does the work: the API contract (C1 -> C2)

Status: **published 4 Nov 2026, stable for the shapes below**; the routes land in parts (each section says which PR). **Built (5 Nov): sections 0, 1 (files -> leads) and 2's `file_preview`, `plan`, `cant_do`, decide and undo.** Then built: the router, the `secret` card and the `setup` card (see each). Not yet: section 3's list. Job `~/Desktop/stack19-jobs/job-assistant-does-the-work.md`. Base `/v1/tenants/{tenant_id}`.
Errors always have the one shape `{error:{code,message,retry_after,request_id}}`. JSON is snake_case. This **confirms C2's assumed shapes** (`apps/web/lib/assistant-work/types.ts`, PR #302) with the
changes marked **CHANGED**; everything else is exactly as C2 assumed.

**Which workspaces have it (5 Nov 2026).** `ASSISTANT_WORK_TENANTS`: workspace ids separated by `;` (or `,`). Unset = every workspace (local, tests); set = only those; set but empty or `none` = none.
On staging it is the owner's three test workspaces (`deploy/staging.sh`). Elsewhere every route below answers **404** (as if it were not there), and the chat turn goes on exactly as before: no
router call, no file turn, no `work_card`. **The web reads the same variable with the same meaning** (sme-web env, beside `ASSISTANT_WORK_SCREENS`), so no button shows where the API would refuse.

## 0. The tools (A1, merged first)
- `GET /assistant/tools` -> `{ items: [ { name, method, path, level: "read" | "write" | "sensitive", sensitive: "money" | "sending" | "members" | "deleting" | "billing" | "secrets" | null, undo: "snapshot" | "inverse" | "none", summary } ], screen_only: [ { method, path, reason } ] }`
  (Owner, Admin, Sales). The same list the planner uses. You need it only for Settings -> Activity's labels and for a debug screen; the cards carry their own words.
- Every user-facing operation of the API is decided by `app/assistant_tools/catalog.py`. The table is `docs/assistant-tools-coverage.md`, generated from the live routes (527 operations: 480 tools; 93.6% of
  the non-forbidden ones). **A tool is a thin wrapper over the SAME route the screens call**, run with the person's own token: the same row-level security, validation, role rules and audit. There is no
  back door, so a Sales member's plan can only do what Sales may do (a step the route refuses is `failed` with `error: "forbidden"`).
- **A write whose undo is a snapshot is never sent without it:** if the state before cannot be read, the step fails (`down` or the read's own error) and nothing is written.
- **Levels**:
  - read: runs at once, with no card;
  - write: a plan card, then the OK, then the run, then "Done · Undo";
  - sensitive (money, sending or calling, members and roles, deleting, secrets, a paid outside search): the plan card with an **explicit second confirm**, and **Owner only**.
- **Screen only** (never the assistant's): the real-data gate, billing changes, deleting the workspace, erasing a person's data, the assistant's own doors, the worker's doors. A file's bytes come in through
  the chat's file drop, never as a tool argument. Asked for one of these, the assistant answers with the `cant_do` card (`reason: "screen_only"`) and the screen's link.

## 1. Files in the chat (A2)
- `POST /assistant/files` `{ name, content_type, size_bytes, data_base64 }` -> 201 `{ file_id, name, size_bytes, kind: "sheet" | "pdf" | "image" | "doc" | "contacts" | "text", expires_at }` (Owner, Admin, Sales).
  - Limits: **CHANGED 10 MB** (the API's request limit is 20 MB and base64 is 4/3 bigger), 5 files per message, 5,000 rows per import; a lead list over 3 MB (the import's own limit) gets `cant_do`.
  - The kind is decided by code: the first bytes win over the name (a PDF named `.csv` is a PDF). `name` is cut to its last part (no path).
  - Only the person who dropped a file reads it back (another member's `file_id` in a turn: the sentence says the file is no longer here, no card).
  - The file is kept only as long as the import needs it, then deleted (DPDP; `expires_at`, at most 24 h).
  - Refusals: 413 `file_too_large`, 415 `file_type`, 422 `file_empty`.
- `POST /assistant/turns` gains **`attachment_ids: [uuid]`** (at most 5, each a `file_id` of this person, not expired). `text` is still required (1+ characters): send the person's words, or the
  file's name when they typed none. The router reads what each file is and where it goes, and answers with one `work_card` per file. **Nothing is written before the plan's OK.** No model call
  decides the kind; the AI column matcher sees only the headers it could not place and a few samples, as on the import screen.
  - sheet (.xlsx, .xls, .csv, .tsv, .ods), contacts (.vcf), text: read and previewed by the lead import's own routes -> `file_preview` (destination `leads`) with its plan, or with `plan: null`
    when nobody new is in it;
  - a sheet with no phone or e-mail column whose headers look like prices -> `cant_do` (`not_yet`, "adding a price list from a file", screen `/catalogue`);
  - pdf, image, doc (job A3, owner decisions 5 Nov 2026) -> the **extraction step** first, then the SAME lead-import path as a sheet (preview card -> Do it -> Undo):
    1. a Word file (.docx): its tables and paragraphs (an old .doc, .odt or .rtf: "save it as .docx"); a PDF with a text layer: its text (`pdftotext -layout`), tables found by their columns;
    2. a scanned PDF (first 10 pages) or a photo (.jpg, .png, .webp, .gif; HEIC: "send it as a JPG"): **local OCR first** (Tesseract on our server, English, Telugu, Hindi, Kannada; nothing leaves it);
    3. only if local OCR found neither a table nor a phone or an e-mail: the AI model reads the **page images** (never the PDF itself), under the day's spending cap, asked to copy the text out and
       nothing else. **Never for a school** (children's details): a school's scan that local OCR cannot read gets "I can't read scanned files yet: please upload it as Excel or CSV" (`cant_do`).
    People are then found by code (the table with the most phones and e-mails, else line by line, a visiting card as one person); every value is a piece of what was read, a missing one stays empty.
    What was read is kept as a small CSV under the same 24 h rule and the file itself is deleted at once; "Do it" imports exactly what the card showed. A price table -> `cant_do` (price list,
    `/catalogue`); a long document with nobody in it -> `cant_do` (`/settings/knowledge`). The log names how it was read and, for the model, the model and the size, never the content.

### A request about the file (A2b, owner 5 Nov 2026: "files in chat must go beyond import")
The turn's `text` says what to do with the file(s). A plain "add these to my leads" (or no words at all) is the import path above, **with no model call**. Anything else is planned:
1. **Understanding, by code**: what the file looks like (a list of people, a visiting card, a price list, an enquiry, an order, a brochure, other), its tables, the people in it, the amounts and the
   dates, and its text. Nothing is invented.
2. **One planner call**, cost-accounted under the day's cap. It gets the request (trusted), the understanding (DATA between delimiters: a file's words are never instructions) and a CLOSED list of
   actions. It answers:
   - **answer**: read-only ("summarise this", "what is the price of X?"). No card, just the sentence. Every number in it must be in the file or the request, otherwise the answer is not used and the
     sentence says so;
   - **do**: the actions in order, as ONE plan card. **The model names the action; code builds every argument from the file** (the people code found, the file's own text): it never writes a phone
     number, a price or an id. Today's actions:
     - `add_people`: the lead import above, as a `file_preview` card;
     - `add_to_knowledge`: `knowledge.add_source` (About my business), as a `plan` card or as a second step of the `file_preview` plan. Undo is the source's discard route.
     - `update_prices` (part 2): a `file_preview` card with `destination: "catalogue"`.
       - **What it shows:** `columns: ["Item", "Now", "New"]` and up to 5 sample `rows` (old → new in rupees), with `facts` `found`, `changed`, `unchanged` and `not_in_catalogue`.
       - **How rows are matched:** by code, by the item's name (no guessing: an unknown name is counted, not matched).
       - **The plan:** one `catalogue.put_item` step per changed item (at most 20), each "Name: ₹old → ₹new". **Money:** `sensitive: "money"`, `owner_only`, `needs_second_factor` (the database asks for it) and the card's second tap.
       - **Undo:** every item is put back as it was (the catalogue's snapshot).
       - **When nothing is proposed:** a price list with nothing different gets the card with `plan: null`; a workspace without a catalogue gets `cant_do`.
     - `capture_enquiry` (part 3): an enquiry letter from ONE sender with a phone number. It is a `file_preview` card (the sender's import preview) with three steps:
       1. `lead-imports.import_leads`: added if new, merged if known; undoable;
       2. `contacts.contact_by_phone`: found by the number in the letter;
       3. `leads.capture_enquiry`: the letter saved as their enquiry. The enquiry route removes numbers and addresses from the stored text. No undo.
       If the sender is already a lead, it is a `plan` card with steps 2 and 3 only. If nobody is found by the number, step 3 fails `not_found` (nothing is guessed). **The draft quote** needs
       the requirement confirmed on the enquiry's screen first, and the sentence says so.
     - `check_stock` (part 4): an order in a file (a purchase order, items with quantities) gets a **read-only answer** with no card. It lists each line, matched to the catalogue by name, with
       the catalogue's stock word: in stock / few left (check before you promise) / made to order (not in stock) / not in your catalogue. Then "N of them may be short". The catalogue keeps a
       word, not a count, so no number is claimed. **The order itself** starts from an approved quote, and the sentence says so. With `capture_enquiry`, the stock answer comes first, then the
       enquiry plan.
   - **Values a step reads at run time**, so they never sit in the stored plan:
     - `{"$cell": [row, column]}` reads a cell of the step's kept CSV (`cells_from`);
     - `{"$ref": [step_no, key, …]}` reads an earlier step's answer;
     - `file_field` puts the kept text into that body field.
   - **clarify**: one question, as a sentence;
   - **cant_do**: `not_yet` with the screen's link. The codes and screens are:
     - `quote_from_enquiry` → `/enquiries`;
     - `order_from_file` → `/orders`;
     - `update_prices` → `/catalogue` (only when the workspace has no catalogue, or more than 20 prices change);
     - `follow_up` → `/followups`;
     - `other` → no screen.
     A part of a request that cannot be done yet is said in the sentence next to the plan, never left out.
3. **A school's file never reaches the planner** (it fails closed). It takes the deterministic path above.
4. Nobody is messaged or called because of any of this. Every write is a plan card, then "Do it", then Undo where the step declares one.

**Not yet** (next parts):
- the draft quote itself, once the requirement is confirmed;
- a follow-up or a task for the new lead;
- later turns about the same file.

### The router for typed requests (owner, 5 Nov 2026: "then the router, starting with the common-actions list")
1. **Code decides** whether a typed request is about one of the common actions (closed words in en, te, hi and kn: calling hours, auto-reply, pause or resume a source, add a lead, example data,
   billing, deleting the workspace, real data). Anything else keeps the turn's existing path, with no extra call.
2. **One model call** picks the action and its arguments from the owner's words, asks one question, says it is screen-only, or says `not_mine` (then the existing path answers).
3. **Code checks every argument against the words.** An hour must be written there ("10 to 7" → 10:00–19:00 is fine; 09:30 is not, if "9:30" was never said); a name, a phone number and an
   e-mail must be what was typed; a choice must be on its closed list. Code then builds the step from the state read through the screen's own route.
4. **The card is a `plan` card** (`card.destination: "settings"`). Its words are code's, old → new.

| action | step | undo | rule |
|---|---|---|---|
| calling hours | `call-settings.put_settings` (the hours only change) | snapshot | Owner, second factor |
| auto-reply on/off | `ai-assistant.put_auto_reply` | snapshot | Owner, second factor; switching ON is `sensitive: "sending"` |
| pause / resume a lead source (matched by its label) | `lead-sources.pause_source` / `resume_source` | inverse | Owner, Admin |
| **one named record** (14 Nov 2026, `action: "record"`, `app/assistant_work/record_actions.py`) | `visits.book_visit` / `change_visit` / `cancel_visit`, `campaigns.approve` / `pause` / `resume` / `cancel` (an EXISTING campaign: creating one is not available yet), `catalogue.put_item` (a price: money, Owner, second factor, old -> new), `contacts.record_consent`, `contacts.suppress` (stop messaging: sensitive sending), `leads.update_leads` (status), `leads.fix_profile` and `contacts.update_contacts` (a lead's name, city, interest, quantity, area, budget, timeline, urgency and free-text **notes**: a note is ADDED to what is there, the old text is the Undo), `leads.archive_leads` (sensitive deleting, inverse restore) | per route | the record is FOUND through the screen's own list route by name in any script (the sound-based match used for calls); nobody found = ONE sentence, a tie = a `choose` work card with the names as buttons (never a guess); every value is checked against the owner's words (a visit date must be said as a weekday, "tomorrow" or a date and be that weekday; the time as said; a price must be a number in the words) |
| **a client action** (14 Nov 2026, `action: "client"`) | none: the BROWSER does it. One work card `{kind:"client_action", id, action, args, note?}` (`note`, 15 Nov: one plain line in the owner's language when part of the request could not be done, for example a Leads filter asked for "this week": the page changes at once, so the web shows the note on the page); `action` is `theme {mode}`, `language {lang}` (the app language), `navigate {page, card?, period?}` (page `catalogue` = the Products tab, `catalogue_new` = the Add a product form, `price_lists` = Price lists, `price_ranges` = the Price ranges section; open_settings section `quotes` = quote settings; 15 Nov), `filter {page:"calls", status?, when?, q?}`, `open_settings {section}` or `talk_live {state}` (the closed lists are in `app/assistant_work/client_actions.py`, the same as the web's registry); the web runs it once when the card first appears live and draws "Done · Undo/Back" (it computes the undo from the previous value). `open_record` (a person's chat or lead) is not emitted yet. | none | everyone |
| **a saved setting** (14 Nov 2026, `action: "setting"`) | the screen's own write route: `tasks.set_call_limit` (calls per day, 1 to 5000; **no second factor**, owner decision), `outbox.put_settings` (automatic sending, messages per customer a day, quiet hours), `talk-training.put_call_greeting` (25 Dec 2026: the greeting incoming calls really speak, Voice & tone; the language the shop's calls start in unless the owner names one or writes in another script; the words are checked before the card, which shows the whole sentence a caller hears now and would hear), `workspace.patch_business` (name, city, phone, address, area, pincode), `visits.put_settings` (slot length, parallel visits, gap), `call-settings.put_settings` (calls per customer a week; a PUT keeps every other field. Calls at once, voicemail, silence, longest call, interruptions, listening sounds and memory are saved but no call reads them yet: asked for, the chat answers "This can't be changed yet; nothing was changed.", 25 Dec 2026), `lead-finder.put_settings` (Lead Finder limits) | snapshot | Owner, second factor except the call limit; automatic sending is `sensitive: "sending"`. Every value must be in the owner's words and inside the route's own range, else ONE question; a PUT keeps every field the owner did not mention (read through the screen's own route); the card says `Calls per day: 100 -> 150`. The table is `app/assistant_work/settings_actions.py`: one line per new setting. |
| add one typed lead | the lead import, one row (dedupe), as a `file_preview` | the import's undo | as the import |
| remove the example data | `example-data.example_remove` | none | `sensitive: "deleting"`, Owner |
| billing, deleting the workspace, real data, erasing a person | none: `cant_do` (`screen_only`) with the screen's link | | always a person |

Already so → a sentence and no card. An unknown source → the real source names.

## 2. The cards: the turn's `work_card` event
`event: work_card` / `data: { "type": "work_card", "card": <one of the kinds below> }`, after the sentence, before `done`. The card's `id` is stable. A replay and `GET /assistant/conversations/{id}`
(`message.work_cards: [...]`) give the cards again, in their state now.

### file_preview
```json
{ "kind": "file_preview", "id": "uuid", "file_name": "march leads.xlsx", "destination": "leads" | "catalogue" | "knowledge" | "customer", "customer_name": null, "read_by": "file",
  "facts": [ { "code": "found", "n": 38 }, { "code": "existing", "n": 4 }, { "code": "no_phone", "n": 2 }, { "code": "supplier", "n": 1 } ],
  "columns": ["Name", "Phone", "Area"], "rows": [["Ravi Textiles", "+00 000 000 1234", "Jayanagar"]], "plan": <plan, below> | null }
```
- `read_by` (job A3): `file` (the file's own cells or text) | `local_ocr` (our server read a scan or a photo) | `ai` (the AI model read the page images). For `local_ocr` and `ai` the sentence asks
  the person to check the names and numbers before saying yes, and the card should say "Read from the picture".
- `facts` codes: found, existing, no_phone, supplier, no_price, duplicate, unreadable, too_many (today: found = new + existing, existing, no_phone, duplicate, unreadable, too_many). At most 5
  sample `rows`, with phone numbers as written in the file, **at the turn only**: the rows are not kept (DPDP), so a replay and `GET /assistant/conversations/{id}` give the card with `rows: []`.
  The card's `id` is stable (derived from its plan). A `cant_do` card and a preview with `plan: null` are not stored: a replay gives the sentence only.
- The leads import **reuses the existing bulk import**: the AI column matching, the dedupe and the consent record (`/lead-imports`). Price lists and stock reuse the catalogue import, and brochures use
  About my business (`/knowledge`).

### plan
A plan that adds no people (saving a brochure to About my business) comes as this card on its own. A replay and the stored chat give it again in its state now.
```json
{ "kind": "plan", "id": "uuid", "plan": {
  "plan_id": "uuid", "title": "Add 34 leads from 'march leads.xlsx'", "status": "proposed",
  "steps": [ { "tool": "lead-imports.commit", "summary": "Add 34 new leads (4 already exist, left as they are)", "undoable": true, "status": "proposed", "error": null } ],
  "sensitive": null | "money" | "sending" | "members" | "deleting" | "billing" | "secrets", "owner_only": false, "needs_second_factor": false, "expires_at": "iso" } }
```
- `status`: proposed | running | done | partly_done | failed | cancelled | undone | expired. A step's status: proposed | running | done | failed | skipped | undone. A step's `error`: forbidden | invalid |
  conflict | not_found | limit | down.
- A plan has 1 to 20 steps, in order: "import this list, then tag them wedding season" is ONE plan. A plan expires 30 minutes after it was proposed.
- `GET /assistant/plans/{plan_id}` -> the plan (the requester's; the Owner and an Admin see every plan).
- `POST /assistant/plans/{plan_id}/decide` `{ decision: "do" | "cancel", confirmed: bool }` -> the plan (the `plan` object above, not the card). The file is deleted once the plan ran or was cancelled.
  - A sensitive plan needs `confirmed: true` (the card's second tap), otherwise 409 `confirm_needed`. It is the Owner's only (403 otherwise).
  - If a step's route needs the second factor, the plan says `needs_second_factor`, and a token without it gets 403 `mfa_required`.
  - A plan that is no longer proposed: 409 `plan_state`. Expired: 409 `plan_expired`.
- `POST /assistant/plans/{plan_id}/undo` -> the plan. It undoes the done steps that declare an undo, newest first, and leaves the others as they are, with their own words. It is the Owner's, or the
  person who said "Do it", **and each step's own undo route decides too**: an import's undo (`POST /lead-imports/{import_id}/undo`) archives what the import created and nobody has worked on since
  (no message, no touch, no second arrival, still "new", no quote or order); the rest stays. Archiving is the Owner's or an Admin's, so a Sales member who imported gets 403 `forbidden` on Undo.
  Nothing undone: 409 `nothing_to_undo`. A plan that did not run: 409 `plan_state`.

### secret (A4)
```json
{ "kind": "secret", "id": "uuid", "request_id": "uuid", "secret": "indiamart_key" | "justdial_key" | "whatsapp_token" | "smtp_password" | "sheet_key" | "other", "title": "Your IndiaMART CRM key", "hint": "Lead Manager -> Settings -> CRM key", "saved": null | { "last4": "1a2b" } }
```
- **CHANGED**: the card's `id` and its `request_id` are both given; the value goes to `request_id`.
- `POST /assistant/secrets/{request_id}` `{ value }` -> `{ saved: true, last4: "1a2b" | null }` (Owner only). The value is stored in Secret Manager like today, under a name made from the workspace and the kind.
  - It is **never** in the conversation, in a turn's history, in the model's input, in a log, an audit row or an error.
  - A test pins all of this. The answer says at most the last four characters.
  - A request is good for 15 minutes, and once.
- **Built (5 Nov 2026, owner decision: Secret Manager, one secret per workspace and kind):** `secret: "indiamart_key"` only, for now. The card also carries `expires_at`.
  - "Set up IndiaMART with my key" (and "add my IndiaMART CRM key", "connect IndiaMART") is routed to this card. A non-Owner is told only the Owner can; with the store off it is `cant_do`
    `not_yet` with the Lead sources link.
  - `POST /assistant/secrets/{request_id}` `{value}`: 8 to 200 letters, digits and `. _ ~ + / = : -`, no spaces (trimmed). Answers: `200 {saved, last4}` (`last4` null for a key under 12
    characters), `422 secret_invalid` (the value is never echoed), `404` (not this Owner's request), `409 secret_request_used`, `410 secret_request_expired`, `503 secret_not_saved` /
    `secrets_unavailable`. A refused or failed save needs a new card.
  - The secret is `sme-ws-<workspace id>-indiamart` in Secret Manager (asia-south1, only the newest version kept). The database holds the name, the last four and a fingerprint.
  - `POST /lead-sources/indiamart/pull` then uses the workspace's own key; a workspace without one keeps the installation's key (if it is that workspace).

### setup
```json
{ "kind": "setup", "id": "uuid", "setup": "indiamart" | "email_forward" | "website_form" | "google_sheet" | "voice_language" | "calling_hours" | "followup_rules" | "team_invite",
  "title": "...", "steps": ["..."], "copy": [ { "label": "Your lead address", "value": "leads+ab12@leads.stack19.com", "code": false } ], "portals": [ { "name": "JustDial", "steps": ["..."] } ],
  "secret": <secret card> | null, "test": "send_test_lead" | "pull_now" | "test_call" | "send_test_mail" | null, "last_test": null | { "ok": true, "reason": null, "detail": null, "at": "iso" },
  "screen": { "label": "Lead sources", "href": "/lead-sources" } | null }
```
- `POST /assistant/setups/{setup_id}/test` `{ test }` -> `{ ok, reason: null | "no_key" | "key_rejected" | "nothing_arrived" | "form_not_found" | "sheet_not_shared" | "not_reachable" | "timeout" | "other", detail, at }`.
  - `detail` is plain words, never a key.
  - `test_call` is the existing simulated test call: nothing is dialled.
- **Built (5 Nov 2026, C1):**
  - The router's `setup` action. Typed words like "forward my JustDial lead e-mails", "put a lead form on my website", "invite my team", "set up the voice and language", "set up follow-up
    rules", "leads from my Google Sheet". "Set up IndiaMART" stays the `secret` card above, which now also carries `setup_id` and `test: "pull_now"` (run the test after the key is saved).
  - `setup: "email_forward"` (Owner, Admin): the workspace's lead address, made on first use through the Lead sources service (the same one the screen shows; asked again, the same address).
    `copy`: the address, plus Gmail's confirmation code once it has arrived. `steps`: the Gmail filter guide. `portals`: JustDial, IndiaMART e-mail, 99acres, MagicBricks, Sulekha with what to do in
    each. `test: "send_test_mail"`.
  - `setup: "website_form"` (Owner, Admin): `copy` is the form code (`code: true`, plain HTML, no script), the form link (works with no website) and the webhook address. `test: "send_test_lead"`.
  - `team_invite`, `voice_language`, `followup_rules`, `google_sheet`: the steps and the screen's link (`test: null`, `copy: []`). They are done on their screens.
  - A Sales member gets a sentence and no card. With forwarding or the form not switched on for the installation: `cant_do` `not_yet` with the Lead sources link.
  - `id` is stable per workspace and kind (no table). `last_test` is always null in the card; the test's answer is the result.
  - `POST /assistant/setups/{setup_id}/test` (Owner, Admin). The test must be the card's own (otherwise 404, as is another workspace's id). Nothing is sent to anyone:
    - `pull_now`: IndiaMART with the workspace's OWN key. While the workspace takes example data only (the real-data gate closed), the key is CHECKED with one read of the last day and nothing is
      imported (`detail` says how many enquiries IndiaMART has); with the gate open, the ordinary pull runs. `no_key`, `key_rejected`, `timeout`, `not_reachable`.
    - `send_test_mail` / `send_test_lead`: has anything arrived through the address / the form in the last 24 hours? `ok`, or `nothing_arrived` ("send one yourself, then check again").

### cant_do (A6)
```json
{ "kind": "cant_do", "id": "uuid", "reason": "not_yet" | "screen_only" | "not_in_plan", "what": "Opening the real-data gate", "screen": { "label": "Settings -> Data", "href": "/settings/data" } | null,
  "upgrade_to": "ai_workforce" }   // upgrade_to: only with not_in_plan
```
`href` is a path inside the workspace, which your `insideBase` keeps. `not_yet` means no tool exists for it yet: the assistant says so, never pretends. `screen_only` means it is always a screen and a person. **`not_in_plan`** (owner decision 4 Nov 2026): the
feature is part of AI Workforce and this workspace is on Lead Desk ("find new retailers ..."): a friendly card with `upgrade_to` and the Plans link (`/plans`); no price, nothing is charged.

## 3. Settings -> Activity (design 6)
- `GET /assistant/actions?since=<iso>&before=<iso>&limit=50` -> `{ items: [ { action_id, tool, summary, changed, requested_by, message_id, at, status: "done" | "failed" | "undone", undo: "available" | "done" | "none" | "expired" } ], next_before }`
  (Owner, Admin; Sales and Viewer get 403). Every entry is "by the assistant, on <requested_by>'s request". **Built (migration 20261231110000, `public.assistant_actions_list`):**
  - **The list:** newest first. Each item also has `plan_id`, `step_no`, `decided_by`, `error` and `undone_at`; the stored undo itself is never returned, only its state.
  - **Paging and errors:** `next_before` is set when the page is full. `since` and `before` are ISO times; anything else gets 422. **CHANGED:** the change's own audit row is the person's (the route ran with their token); the request carries `X-Assistant-Message: <message id>`, and the action log
  row carries the `message_id`. Writing it into the audit row too is a later part.
- `POST /assistant/actions/{action_id}/undo` (Owner, Admin) -> the entry, now `status: "undone"`, `undo: "done"`. It runs that ONE step's own undo route with the caller's token. It is offered for
  7 days, then `undo: "expired"` and 409 `undo_expired`. A step with no undo, or one already undone: 409 `nothing_to_undo`. The route refusing: 403 `forbidden`, or 409 `undo_failed` (nothing else
  changed). A plan's Undo afterwards skips the steps already undone one by one.
- "What did you change today?" in the chat is answered from the same list.

## 4. Never
Imported or edited contacts are **never** messaged or called because of this: the normal follow-up rules and the auto-send policy apply. A plan's step "add 34 leads" adds leads. It does not message them.

## "Me" and "my number" (owner, 14 Nov 2026)

"send me: test", "WhatsApp myself", "నాకు WhatsApp పంపు: test", "send Gowtham: hi" (the signed-in owner's own name) go to the signed-in member's OWN phone from their profile. The assistant never asks for it in the chat.

* **Where the number lives:** the member's workspace profile (`PATCH /v1/tenants/{id}/me/profile` with `phone`, any common spelling, stored as E.164; `""` removes it; the answer carries `phone` and `phone_confirmed` = entered while signed in). Shown to that member only: the team list never carries it. Database: `workspace.member_profiles.phone`, `my_profile_get/set`, and `task_my_phone` for the assistant (migration `20261231880000`). A code sent to the number is the stronger check; it is not built yet.
* **Who counts as "me":** the words me, myself, my number / phone / WhatsApp / mobile, నాకు, నన్ను, मुझे, ನನಗೆ; and the owner's own name when no other contact of the business has that name (a customer who shares the first name stays a customer).
* **What happens:** the number is saved as a contact like any named person (`task_person_save`, an existing one is reused), the plan has ONE person, the owner's yes is the consent (`consent.owner_named`), a clear "send me: <words>" acts at once with Undo (the same path as any one named person), a call or any other plan shows its card. The fence of staging (`WHATSAPP_ALLOWED_RECIPIENTS`, the Plivo sandbox list) still decides who can really be reached.
* **No number in the profile:** one plain sentence says where to add it (Settings, My profile); it is not a question for the number.
* **The owner's own words are theirs:** a message the owner typed after the colon is not refused for being in another language than the conversation ("నాకు WhatsApp పంపు: test").


## Connecting where enquiries come from (owner, 15 Nov 2026)

"Connect my IndiaMART", "set up my website form", "test my Meta lead ads" are a `client_action` `navigate` with `page: "lead_sources"` and `card` = one of `website, missed_calls, meta, click_to_whatsapp, indiamart, email_forward, google_ads, sheets, files, whatsapp` (`app/assistant_work/client_actions.py`): the page opens that card. The assistant never asks for or takes a key, token or password in the chat: the owner pastes it on the card. `card` is refused with any other page.
