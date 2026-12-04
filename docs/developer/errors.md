# Errors

Every error has the same shape. Log the `request_id`; quote it when you ask for help.
```
{"error": {"code": "consent_required", "message": "...", "retry_after": null, "request_id": "..."}}
```
`retry_after` (seconds) is set when waiting helps. Do not parse `message`: it is for people and may change; **`code` is the contract.**

| Code | Status | What it means | What to do |
|---|---|---|---|
| `invalid_key` | 401 | The key is missing, unknown, rotated or revoked | Check the `Authorization: Bearer` header; make or rotate a key |
| `missing_scope` | 403 | The key lacks the scope this route needs | Make a key with the scope ([Authentication](authentication.md)) |
| `ip_not_allowed` | 403 | The request came from outside the key's IP allow-list | Use an allowed address or change the list |
| `idempotency_key_required` | 400 | A create request had no `Idempotency-Key` | Send one ([Idempotency](idempotency.md)) |
| `idempotency_conflict` | 409 | That key was used with a different body | Use a new key for a new thing |
| `consent_required` | 422 | The lead has no consent, or the call's lead has none on file | Send `consent.given: true` only when the person really agreed |
| `invalid_lead` | 422 | The lead body is wrong (see `fields`) | Fix the named fields |
| `lead_has_no_number` | 422 | A call or contact needs a phone number | Add a valid phone |
| `number_on_dnd` | 422 | The number is on the do-not-disturb list | Do not contact this number |
| `invalid_call` | 422 | The call body is wrong; only `lead_id` and `dry_run` are allowed | Fix the body |
| `invalid_campaign` | 422 | The campaign body is wrong (see `fields`) | Fix the named fields |
| `no_usable_contacts` | 422 | Every contact of the campaign was refused (see `refused`) | Fix the contacts |
| `wallet_empty` | 402 | The workspace's wallet does not cover a call | The owner tops up the wallet |
| `too_many_calls` | 429 | Too many calls open at once in the workspace | Wait and retry (`retry_after`) |
| `rate_limited` | 429 | Too many requests (60 a minute per key, and other per-minute limits) | Wait `Retry-After` seconds ([Rate limits](rate-limits.md)) |
| `not_found` | 404 | No such object in your workspace (another workspace's id is the same) | Check the id |
| `live_not_available` | 422 | Live keys are not available yet ([Sandbox and live](sandbox-and-live.md)) | Use a test key |
| `too_many_keys` | 409 | The workspace already has 10 active keys | Revoke one first |

Server problems (5xx) are rare; retry with the same `Idempotency-Key` and a growing wait.
