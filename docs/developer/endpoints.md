# Endpoints

All under `$BASE_URL/api/v1`, JSON, snake_case, times in ISO 8601 UTC. Errors always have the shape `{"error": {"code", "message", "retry_after", "request_id"}}`; see [Errors](errors.md). The generated reference is `docs/contracts/developer-api.openapi.json`; a Postman collection is next to it.

## Who am I
`GET /me` (any key). The key's name, scopes and workspace; never the secret.
```
curl -s $BASE_URL/api/v1/me -H "Authorization: Bearer $API_KEY"
```

## Leads
**`POST /leads`** (`leads:write`, `Idempotency-Key` required). Body: `name` (1 to 120 characters), one of `phone` (E.164) or `email`, optional `source`, `language` (`te en hi kn ta ml mr`), `notes` (up to 2,000 characters), `custom_fields` (up to 20 text pairs), and **`consent`**: `{"given": true, "text": "...", "at": "<time>"}`. **Without `consent.given: true` the lead is refused** (`422 consent_required`): Stack19 does not call or message anyone who has not agreed.
```
curl -s -X POST $BASE_URL/api/v1/leads -H "Authorization: Bearer $API_KEY" -H "Idempotency-Key: order-1042" -H "Content-Type: application/json" \
  -d '{"name":"Ravi Kumar","phone":"+919800000001","email":null,"source":"website","language":"te","notes":"Wants 40 sarees for a wedding","consent":{"given":true,"text":"I agree to be called about my enquiry."}}'
```
Answer `201` with the lead: `id`, `mode`, `status`, `outcome`, `next_step` (`call`, `call_at`, `follow_up`, `none`), `next_step_at`, `blocked` (`dnd` or `calling_hours` or null), `duplicate`, `calls`. The same phone in the workspace comes back as the existing lead (`200`, `"duplicate": true`).

**`GET /leads/{id}`** and **`GET /leads?updated_since=&limit=&after=`** (`leads:read`). Oldest change first, at most 100 a page: `{items, next_after}`. Another workspace's lead is `404`.
```
curl -s "$BASE_URL/api/v1/leads?limit=50" -H "Authorization: Bearer $API_KEY"
```

**`POST /leads/bulk`** (`leads:write`): up to **100 leads** in one request: `{"leads": [ ... ]}`. Each lead takes the same fields as `POST /leads` plus a required `source_ref` (1 to 90 characters, your own id for that lead). No `Idempotency-Key` header: `source_ref` is the key, so sending the same batch again is safe and stored leads come back as `replayed`.

The answer is `200` with one result per lead, in your order: `{"results": [{"index": 0, "source_ref": "a-1", "status": "created", "lead": {...}, "error": null}], "counts": {"created": 1, "replayed": 0, "duplicate": 0, "refused": 0}}`. `status` is `created`, `replayed`, `duplicate` or `refused`; a refused lead has the same `error.code` as `POST /leads` would answer and does not stop the others. See [rate limits](rate-limits.md) for how many leads a minute a key may send.

```bash
curl -s -X POST $BASE_URL/api/v1/leads/bulk -H "Authorization: Bearer $API_KEY" -H "Content-Type: application/json" \
  -d '{"leads":[{"source_ref":"a-1","name":"Ravi Kumar","phone":"+919800000001","consent":{"given":true,"text":"I agree to be called"}}]}'
```

## Calls
**`POST /calls`** (`calls:write`, `Idempotency-Key` required): `{"lead_id": "<id>", "dry_run": false}`. In test mode the call is **simulated**: nobody is dialled. The workspace's own gates apply in this order: the lead is yours, it has a number, consent is on file, not on the do-not-disturb list, the wallet covers a call, capacity (at most 10 open calls and 10 calls a minute). Calling hours (Monday to Saturday, 10:00 to 19:00 India time) never refuse: outside them the call is queued for the next opening.
```
curl -s -X POST $BASE_URL/api/v1/calls -H "Authorization: Bearer $API_KEY" -H "Idempotency-Key: call-1042" -H "Content-Type: application/json" -d '{"lead_id":"<id>"}'
```
**Dry run**: `{"lead_id": "<id>", "dry_run": true}` evaluates every gate and lists each result (`gates`, `would_place`, `blocked_by`); it needs no idempotency key and stores nothing.

**`GET /calls/{id}`** and **`GET /calls?lead_id=&limit=&after=`** (`calls:read`): `status` (`queued`, `in_progress`, `completed`, `failed`), `outcome`, `scheduled_for`, `started_at`, `ended_at`, `duration_seconds`, `summary`, `transcript` (always null in test mode), `cost`.

## Campaigns
**`POST /campaigns`** (`campaigns:write`, `Idempotency-Key` required): a list of consented contacts and a job: `{"name": "...", "language": "hi", "job": {"name": "Follow up", "goal": "..."}, "contacts": [<a lead body>, ...1 to 500]}`. Each contact is checked on its own; the refused ones come back in `refused` with their position and a code, the rest are added. Nobody is called by the API: **the owner starts a campaign in the app**.
**`GET /campaigns/{id}`**, **`GET /campaigns?limit=&after=`** (`campaigns:read`).

## Usage and activity
**`GET /usage`** and **`GET /activity?limit=&before=`** (`usage:read`). Usage: requests, leads, simulated calls, campaigns and errors for today and this month, with your limits. Activity: your API requests of the last 30 days, newest first: the method, the route template (never the real path), the status and the time. **No body, query string, address or key is ever kept.**

## Paging
Lists return `next_after` (or `next_before` for activity). Send it back as `after` (or `before`) to get the next page; when it is null you have everything.
