# Store visits, locally (job AS, ADR 0067)

> **Which local stack (job BG, [two-local-stacks.md](two-local-stacks.md)).** The make targets and scripts here default to the AGENT stack (`make agent-db-up`; your own API on 8001, web on 3001). The owner runs the same steps on the demo stack with `STACK=owner` (Supabase 54321/54322, API 8000, web 3000). Where this page names `make db-start`, `supabase_db_sme-ai` or port `54322`, that is the owner's stack; the agent stack is `make agent-db-up`, `supabase_db_sme-ai-agent` and `54422`.

Everything here is the LOCAL stack, synthetic data only. Nothing is sent to anyone: the only channel is the outbox's stand-in (`OUTBOX_ADAPTER=fake`).

## See it
1. `make db-start`, then your own API on a free port (for example `API_PORT=8001`; ports 3000 and 8000 are the owner's demo).
2. `SEED_API_URL=http://localhost:8001 make seed-demo` books eight invented visits for today and tomorrow (India date) in mixed states and prints them. Running it again the same day changes nothing; on another day it adds that day's.
3. As the demo owner: `GET /v1/tenants/{id}/visits/today`, `GET /visits?from=...&to=...`, `GET /visits/slots?date=...`, `GET/PUT /visits/settings`.

## Messages
A confirmation or a reminder goes into the outbox (`POST /visits/{id}/messages`). With the global switch off (the default) it is blocked as `switch_off`. To see it queue: `make seed-demo-outbox` turns the switch on and automatic sending on for the demo business (see `outbox-local.md`). In quiet hours (21:00 to 09:00 India time) it waits for 09:00. A message in Tamil or Malayalam always waits for a person until `APPROVED_LANGUAGES` in `app/visits/texts.py` names the language (Telugu, Hindi and Kannada: owner approved unread, 24 Dec 2026).

## Tests that pin the clock
`supabase/tests/database/77_as_store_visits.test.sql` replaces `app.outbox_now()` for its own transaction. Run it at another hour with `PGOPTIONS='-c tests.visit_pin=2026-10-05T23:30:00+05:30'` (the dates in it assume the pin falls on Monday 5 October 2026). `tests/integration/test_visits_api.py` runs twice, pinned to 14:00 IST and to 23:30 IST, and has a test for the minutes around midnight.
