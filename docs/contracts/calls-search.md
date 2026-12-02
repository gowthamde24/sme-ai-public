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
* **How long a transcript exists today:** a call's transcript is kept until the workspace is erased. There is **no age-based clean-up of call transcripts yet**: the workspace's retention setting "voice transcripts" (7 to 3,650 days, `privacy.retention_settings.voice_days`) covers the Owner's own voice chat messages, NOT phone-call transcripts. So a search can find calls of any age. This is a decision for the owner/planner before launch: either say "kept until you delete the workspace" in the privacy text, or add a call-transcript retention setting (small migration: a `calls_days` field and one more line in the clean-up). The search follows whatever the stored transcript is: once a transcript is erased (set to null) its words are gone from the search at once.
* **A person's own erasure request** (DPDP) replaces the call SUMMARY text containing their words, but the registry has no sweep entry for the transcript: their words stay in `transcript` (and so in this search) until the workspace is erased. This is a gap in the erasure registry, found while building this route; it needs its own decision and migration (`erasure.registry`: a `sweep` strategy for `phone_calls.transcript`). It is NOT fixed by this route.
* Words are matched without stemming and without accents folding; Telugu, Hindi, Kannada and English work (whole words and word starts). A middle-of-word match ("ఈరలు" inside "చీరలు") does not.

## How it is built (for the reviewer)
* One function `public.phone_calls_search(p_tenant_id, p_q, p_who, p_direction, p_limit, p_offset)`: security definer, role check first (`owner`, `admin`), `set statement_timeout = '3s'`, every query filtered on `tenant_id = p_tenant_id`.
* Index plan: `app.phone_call_text(transcript)` (immutable: all `text` and `text_en` of the lines joined) and a GIN index on `to_tsvector('simple', app.phone_call_text(transcript))`, partial `where transcript is not null`. Query: `to_tsquery('simple', 'w1:* & w2:*')` built from the words after stripping every character that is not a letter, a digit or a combining mark. The planner uses the GIN index to find candidate calls of the workspace (a bitmap AND with the tenant index), then the per-line match runs only on those (at most 2,000).
* `who = caller` re-checks each line (`who = 'caller'`) so a word said only by the assistant does not count; `any` needs no re-check beyond picking the lines.
* No model is called; nothing is logged but the route; the words are not in the audit log.
