# Rate limits

Per key:
- **60 requests a minute** on everything. Over it: `429 rate_limited` with a `Retry-After` header (seconds). Every answer carries `X-RateLimit-Limit` and `X-RateLimit-Remaining`.
- **200 leads a minute** through `POST /leads/bulk` (100 at most in one request). The request itself counts once towards the 60. The whole batch fits or none of it: `429 rate_limited` with `Retry-After` stores nothing, and `422 bulk_too_large` means the batch can never fit.
- **10 calls a minute**, **5 campaigns a minute**, and **10 open calls at once** in the workspace (`429 too_many_calls` or `429 rate_limited`).

Per workspace: **120 requests a minute across all keys together**, so adding keys does not add capacity. The same `429 rate_limited` answer.

A good client: read `Retry-After`, wait, retry the same request with the same `Idempotency-Key`; spread bulk work over minutes; use [webhooks](webhooks.md) instead of polling.
