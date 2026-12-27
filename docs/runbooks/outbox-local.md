# Runbook: the outbox on the local stack (job AT, ADR 0066)

> **Which local stack (job BG, [two-local-stacks.md](two-local-stacks.md)).** The make targets and scripts here default to the AGENT stack (`make agent-db-up`; your own API on 8001, web on 3001). The owner runs the same steps on the demo stack with `STACK=owner` (Supabase 54321/54322, API 8000, web 3000). Where this page names `make db-start`, `supabase_db_sme-ai` or port `54322`, that is the owner's stack; the agent stack is `make agent-db-up`, `supabase_db_sme-ai-agent` and `54422`.

Everything here is local and synthetic. **Nothing is ever sent to anyone**: the only channel is a stand-in inside the API process (`OUTBOX_ADAPTER=fake`, the only value that exists). A real WhatsApp channel is a later job and needs the owner's written approval.

## The switches (all closed by default)
| Switch | Who | Default | How |
|---|---|---|---|
| Global kill switch (`outbox_enabled`) | the operator | OFF: every message is blocked (`switch_off`), nothing queued goes | local: `./scripts/dev-enable-outbox.sh on` (or `off`) |
| Automatic sending for a business | its Owner, second factor | OFF: every message waits for a person (`auto_off`) | `PUT /v1/tenants/{id}/outbox/settings {"auto_send_enabled": true, "per_customer_daily_limit": 3}` |

## Try it
```
make db-start
make dev-api-local              # leave running
make seed-demo-manual           # once: the DEMO business
make seed-demo-outbox           # switches the kill switch on locally, then makes: one message that goes by itself, a Telugu price and a reply to a complaint that WAIT, one blocked, one call request
```
Then, as the demo owner: `GET /outbox/messages` (the log), `GET /outbox/approvals` (the queue), `POST /outbox/messages/{id}/edit|approve|reject`, `POST /outbox/dispatch`, `POST /outbox/messages/{id}/mark-sent` ("I sent it": the Owner or Admin sent an approved message by hand from their own WhatsApp; only with `OUTBOX_WHATSAPP=true`, on in staging and off in production; adapter `manual`, 409 `not_approved` / `already_sent` / `being_sent`, the same call again answers `replayed: true`; the assistant has no tool for it), `GET|POST /call-requests`. Approving a message and approving a call need the Owner's (or Admin's, for messages) second factor.

**The web's Today must know the new kinds `outbox_approval` and `call_approval` first.** An older web build shows an error for Today (it checks every item strictly) while one of them waits. If you see that, `make db-reset` and `make seed-demo-manual` give you the old Today back.

## What the policy does (the short version; the full rules are in ADR 0066 and the migration header)
* Goes by itself: a reply within 24 hours of the customer's message; catalogue, hours, location; visit booking, confirmation, reminder; a follow-up without prices; an order status without amounts. Between the business's quiet hours (default 21:00 to 09:00 India time; the Owner can set the start between 19:00 and 23:00 and the end between 07:00 and 10:00 with a second factor) it waits for the morning.
* Waits for a person (the default): money in any of English, Telugu, Hindi, Kannada, Tamil (a rupee sign, rupee words, price, discount, GST, advance, payment, refund, credit, UPI, bank...), a promise or guarantee, a complaint, anything the assistant flagged or was unsure about, anything uncategorised, a "reply" with no message from the customer in the last 24 hours.
* Blocked: the kill switch is off; the customer asked us to stop (STOP is `POST /contacts/{id}/suppress`); the contact is erased; no phone; no suppression key on record; no opt-in and no contact history; more than the per-customer daily limit (default 3) today.
* The first message to a customer carries "This message is from the business's AI assistant." (the same English sentence under a Telugu, Hindi or Kannada message since migration 20261231998844; Tamil, Malayalam and Marathi have their own).
* A person can approve what waited (even money), edit it, or reject it. The blocks are checked again at approval and at dispatch.

## Dispatch
Owner and Admin dispatch right after they submit or approve, and with `POST /outbox/dispatch`. A worker (`make dev-worker-local`, job AW) also releases what is due every minute for businesses that switched automatic sending on: `docs/runbooks/scheduler-local.md`, ADR 0068.

## Stop everything
`./scripts/dev-enable-outbox.sh off` (nothing is claimed while it is off; the queue waits). To remove the demo rows: `make db-reset`.

## Job BB additions
* **The steps of a message** (made, queued, held, needs approval, approved, rejected, edited, blocked, sent, failed; who and when; no text) are in `events` of `GET /outbox/messages/{id}`. In SQL: `select kind, reason, at, actor_kind from outbox_events where message_id = '...' order by seq`.
* **The log** filters on the server: `GET /outbox/messages?tab=waiting|scheduled|sent|blocked&customer=Ravi&from=2026-10-01&to=2026-10-04&limit=30&after=...`; `GET /outbox/summary` gives the counts. `POST /outbox/dispatch` is this business's button and says what is still waiting.
* **The English gloss** goes in `gloss_en` on submit and edit.
* **Quiet hours**: `PUT /outbox/settings` with `quiet_hours_start` (19 to 23) and `quiet_hours_end` (7 to 10).
* **Photos for a real channel**: see `docs/runbooks/scheduler-local.md` (the worker signs five-minute addresses for the photos of the messages it claims).
