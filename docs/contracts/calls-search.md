# Search the words said on calls (2 Dec 2026, C1; for C2's screen)

`POST /v1/tenants/{t}/calls/search`: which calls contain these words, with the lines that match. **Owner and Admin only** (Sales and Viewer: 403 `forbidden`, the same rule as the transcript in `GET /calls/{id}`). Read-only: nothing is written. Server flag: none (it reads what the call detail already shows). Migration `20261231996100_call_search.sql` (additive).

It is a POST (a body, not a URL) on purpose: what a person searches for is customer words and must never sit in a URL, an access log or a browser history. The words are never logged by the server (the route path is logged, not the body).

## Request
```json
{ "q": "silk saree", "who": "any" | "caller", "direction": "any" | "inbound" | "outbound", "limit": 10, "offset": 0 }
```
* `q`: 2 to 80 characters after trimming; at most 6 words (more: 422 `validation_error`). The words are ALL required (AND), in any order, in the same call (not necessarily in the same line); the match is on whole words and on the START of a word ("చీర" finds "చీరలు", "sar" finds "saree"). No wildcards, quotes or operators: they are treated as ordinary characters.
* `who`: `caller` (default `any`) looks only at what the caller said; `any` at both sides.
* `direction`: default `any`.
* `limit` 1 to 25 (default 10), `offset` 0 to 500 (default 0). Results are newest call first (call start, then id). There is no total (it would cost a full count): `has_more` says whether another page exists. A search never reads more than the newest 2,000 calls of the workspace that contain the words (bounded work); `limited: true` says it stopped there.

## Response (200)
```json
{ "items": [ {
    "call_id": "uuid", "created_at": "…", "direction": "inbound" | "outbound", "status": "completed" | "cut_short" | "asked_person" | …,
    "language": "te" | null, "duration_s": 74 | null, "contact_id": "uuid" | null, "contact_name": "Ravi" | null,
    "matches": [ { "i": 3, "who": "caller" | "assistant", "t": 21.4, "text": "…the line, at most 300 characters…", "text_en": "…" | null } ],
    "more_matches": 2 } ],
  "has_more": true, "limited": false, "next_offset": 10 | null }
```
* `matches` holds at most 3 lines of the call (the first by position); `more_matches` counts the rest. `i`, `who`, `t`, `text`, `text_en` are the same fields as the call detail's transcript lines, so the page can open the call at line `i`. A match is found in `text` OR in `text_en` (the English of the line, when it exists), so an English word finds a Telugu call.
* A call without a stored transcript (none was kept, or erased) never matches.
* Empty result: `{ "items": [], "has_more": false, "limited": false, "next_offset": null }`.

## Errors
403 `forbidden` (Sales, Viewer); 422 `validation_error` (q too short/long/too many words, limit/offset out of range); 404 never (a search of nothing is an empty list); 503 `calls_unavailable`.

## What it can see, and for how long (honest retention rules)
* It searches **exactly the transcripts that `GET /calls/{id}` shows to the same person**, in the workspace of the URL only (the database function filters on the workspace and checks the role; another workspace's calls can never appear).
* **HARD DEPENDENCY: migration `20261231996300` (a person's erasure reaches what was said on their calls) must be applied BEFORE this route is enabled in any release.** Without it a person's own words would stay searchable after their erasure request. The release plan lists the two migrations in that order (996300, then 996500).
* **How long a transcript exists:** the published privacy text says call text is kept while the business uses the product and is deleted with the workspace. That does not change. The business can OPT IN to an earlier deletion: `PUT /v1/tenants/{t}/calls/text-retention {"days": 30|90|180|365|null}` (Owner with a second factor; Owner and Admin read it with GET; default `null` = never until the workspace is deleted; migration `20261231996400`). When on, the worker (hourly) empties the transcript of FINISHED calls older than that; the call, its summary, the answers it captured, outcome, duration and cost stay. The workspace retention setting "voice transcripts" (7 to 3,650 days) is a different thing: it covers the Owner's voice chat with the assistant, not phone calls. Once a transcript is emptied or erased its words are gone from the search at once. The settings page says (suggested honest line for C2): "Words said on calls are kept until you delete your workspace, unless you choose to delete them after 30, 90, 180 or 365 days. Summaries and notes are not deleted."
* **A person's erasure request (DPDP)**, executed by the Owner, now also erases what was said on their calls (migration `20261231996300`), found in these ways, and ONLY these:
  1. the calls linked to the person's contact record (every call we placed to them; an incoming call once it is linked to their contact): transcript, summary, captured answers and the corrections are erased whole;
  2. incoming calls whose KEPT call-back number is the person's (a number is kept only while a to-do needs a call-back, at most 14 days);
  3. any other call of the workspace whose transcript (text and English), captured answers or corrections contain their e-mail address or telephone number AS WRITTEN: that identifier is replaced inside the text, the rest of the call stays;
  4. a call that only mentions their NAME is not touched (a name is not an identifier): it is listed for the Owner to review in the erasure result (table, column, call id; never a word).
  **What cannot be found:** an incoming call that was never linked to a contact, is older than 14 days, and where the person said neither their number nor their e-mail. The telephone number of an incoming call is not stored (the last three digits only), so nothing in the database says whose call it was. Suggested honest sentence for the privacy text (C2): "If you ask us to erase your data, we erase the calls we can link to you: calls we made to you, and calls where we kept your number or you said your number or e-mail. A call from an unsaved number that is older than 14 days, in which you did not say your number or e-mail, cannot be linked to you; ask the business to delete it."
* Words are matched without stemming and without accent folding; Telugu, Hindi, Kannada and English work (whole words and word starts). A middle-of-word match ("ఈరలు" inside "చీరలు") does not.

## Audit and limits
* **One audit entry per search** (`calls.search`: who, when, the LENGTH of the query, the number of words, `who`, `direction`, the number found: never the words). 
* **Rate limit:** 20 searches a minute per person; the 21st answers 429 `search_too_often` (retry after about a minute).
* No snippets of other workspaces (the function filters on the workspace and the role before anything else); nothing is logged but the route (the path is logged, the body never).

## How it is built (for the reviewer)
* One function `public.phone_calls_search(p_tenant_id, p_q, p_who, p_direction, p_limit, p_offset)`: security definer, role check first (`owner`, `admin`), `set statement_timeout = '3s'`, every query filtered on `tenant_id = p_tenant_id`.
* Index plan: `app.phone_call_text(transcript)` (immutable: all `text` and `text_en` of the lines joined) and a GIN index `phone_calls_transcript_words_idx` on `to_tsvector('simple', app.phone_call_text(transcript))`, partial `where transcript is not null`. Query: `to_tsquery('simple', 'w1':* & 'w2':*)` built from the words after cutting at every character that is not a letter, a digit or an Indic-script character (so no operator or wildcard survives). The planner uses the GIN index to find candidate calls of the workspace (at most the newest 2,000), then the per-line match runs only on those.
* `who = caller` re-checks each line so a word said only by the assistant does not count.
* No model is called. `CREATE INDEX` takes a short write lock on `phone_calls`: run the migration in a quiet minute (the table is small today).
