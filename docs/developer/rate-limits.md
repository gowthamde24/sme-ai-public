# Rate limits

Per key:
- **60 requests a minute** on everything. Over it: `429 rate_limited` with a `Retry-After` header (seconds). Every answer carries `X-RateLimit-Limit` and `X-RateLimit-Remaining`.
- **10 calls a minute**, **5 campaigns a minute**, and **10 open calls at once** in the workspace (`429 too_many_calls` or `429 rate_limited`).

Per workspace: **120 requests a minute across all keys together**, so adding keys does not add capacity. The same `429 rate_limited` answer.

A good client: read `Retry-After`, wait, retry the same request with the same `Idempotency-Key`; spread bulk work over minutes; use [webhooks](webhooks.md) instead of polling.
