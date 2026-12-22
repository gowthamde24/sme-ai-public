# The launch switch (14 Dec 2026; migration 20261231998070; API `app/launch`)

Everything is deployed hidden. On the day, at a time the owner chooses, he presses ONE button and public sign-up opens. The release leaves it **CLOSED**.

## The single source of truth
The database row `signup.settings.open` (default `false`). The old places follow it:
- the website's and the app's sign-up buttons READ `GET /v1/public/launch` (below) at request time;
- the API's `signup_trial_claim` (the free start) already refuses while it is closed;
- the environment keeps only the hard "never" overrides: `NEXT_PUBLIC_SIGNUP_OPEN=0` on the web, and `SIGNUP_OPEN` off on the API (the phone-code and free-credit routes then do not exist).
- The login service's own switch (Supabase, Authentication, "Allow new users to sign up") is a THIRD place: it must be ON at launch. The pre-flight reads it from the login service's public settings (`/auth/v1/settings`, `disable_signup`) and shows red while it is off.

## Public read: `GET /v1/public/launch` (no sign-in; 600 a minute per caller address; `Cache-Control: public, max-age=15`)
`{"open": false}` or `{"open": true, "since": "<iso time>"}`. Nothing else. The API answers from a 15-second cache per instance and never says "open" by guess: when the database cannot be asked the last answer stands, with none it is closed.
The web reads it per request (not baked in at build) and keeps its own 15 to 20 second cache. 404 only when the API has no launch service (never in a normal deployment).

## The owner's view and the button (ADMIN_ACTIONS; Stack19 staff only)
- `GET /v1/admin/launch` (owner, support) -> `{open, since, by, closed_at, waitlist_count, preflight: [{key, label, status, ok, detail}]}`. `status` is `green | amber | red | info`; `ok` is false only for red. The button stays pressable on red: the screen warns. `starting_plan` (21 Dec 2026) is red unless new businesses start on `free_trial`, the plan id behind Pay per use; `early_access` is never charged.
- `POST /v1/admin/launch/open` `{confirm: "LAUNCH", reason}` and `POST /v1/admin/launch/close` `{confirm: "CLOSE", reason}`: OWNER only, the typed word, a reason of at least 3 characters, one audit row (`launch_open` / `launch_close`). **No authenticator code per action** (asked at sign-in only, migration 998055). Errors: `422 confirm_mismatch`, `422` for a body without a reason or with any other field, `409 already` when it is already so, `403` for anyone but the owner.
- Opening ALSO opens the assistant to every workspace (`agent_definitions.allowed_tenants = null`; the old list is kept in `signup.launch_state.previous_allowed`): there is no per-customer approval any more. Closing ONLY closes sign-ups: people who signed up keep what they have. The assistant's emergency stop is still the platform flag `agents_enabled`.

## The pre-flight (computed from real state; never a value or a key)
`api`, `worker` (the scheduler's last tick: red when older than 3 intervals), `auth_signups` (login service allows new users), `api_signup` (SIGNUP_OPEN on the API), `phone_code` (sender whatsapp or sms: green; fake: amber; none: red), `pricing` (PRICING_V2 on), `assistant` (flags on; open to all or how many workspaces), `assistant_health` (failed share of runs in the last hour; any answer in 24 hours), `claude` (provider and key set), `voice` (voice key set), `payments` (Cashfree live / sandbox / none), then `info` lines: WhatsApp, developer API and outgoing webhooks, free start amounts and caps, waiting list, newest migration. The one-time Cloud Run settings these read are in the go-live sheet.

## Database
`signup.launch_state` (one row), `public.launch_state()` (anon), `public.admin_launch_status()`, `public.admin_launch_set(open, confirm, reason)`. pgTAP 388.

Sign-up settings (16 Dec 2026): `GET /v1/admin/launch` also carries `signup`, and `PUT /v1/admin/launch/signup-settings` changes it: see docs/contracts/admin-launch-settings.md.
