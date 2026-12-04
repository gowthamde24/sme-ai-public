# Stack19 developer API: documentation

For a developer who builds on a business's Stack19 workspace: send leads in, ask for calls, read results, and get told by webhook when something happens. Written in plain English; every statement here is checked against the code and the generated OpenAPI file (`docs/contracts/developer-api.openapi.json`).

| Page | What it answers |
|---|---|
| [Quick start](quick-start.md) | Make a key, post a lead, see the call result: 10 minutes |
| [Authentication](authentication.md) | Keys, scopes, the IP allow-list, rotating and revoking |
| [Endpoints](endpoints.md) | Leads, calls, campaigns, usage, activity, with curl examples |
| [Idempotency](idempotency.md) | Retrying safely |
| [Errors](errors.md) | Every error code, what it means, what to do |
| [Rate limits](rate-limits.md) | How many requests, and what a 429 tells you |
| [Webhooks](webhooks.md) | Events, signing, retries, what a good receiver does |
| [Sandbox and live](sandbox-and-live.md) | What test mode is, and what live mode needs |
| [Versioning and deprecation](versioning-and-deprecation.md) | What may change, and how much notice you get |

Base address: shown on the workspace's **Settings, Developers** screen. In the examples it is `$BASE_URL`; your key is `$API_KEY`. A key is never put in a URL.
