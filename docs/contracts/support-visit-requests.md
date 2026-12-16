# Contract: support asks to look at a workspace (C1 -> C2), 16 Dec 2026

Owner: everything before launch. A workspace can turn "Require my OK before support views my account" ON (Settings, Privacy, Support visits). Until now support was simply refused (409 `owner_ok_required`) and the Owner was never told. Now support makes a REQUEST with a short reason; the Owner sees it in Today and on the Support visits screen and says Allow (the existing 30-minute approval) or Not now. No setting: always there. Migration 20261231998200.

## Staff (owner, support; second factor proven; in the staff log)
`POST /v1/admin/businesses/{tenant_id}/access-request` `{ reason_text }` (3 to 300 plain characters) -> 201
* `{ requested: true, id, state: "open", created_at, expires_at }` (a request ends by itself after 24 hours; at most ONE is open per workspace, so asking again answers the open one), or
* `{ requested: false, reason: "not_required" }` when the workspace never asked to be asked first: open the business with a reason as usual.
Refusals: 403 `not_staff` / `second_factor_required`, 401 `session_ended`, 422 `reason_required` (too short) and validation, 404 for an unknown workspace.
After the Owner allows, `POST /v1/admin/access` works for 30 minutes exactly as before (no other change there).

## The Owner (Owner only; a 403 for everyone else)
* `GET /v1/tenants/{t}/support-access/requests` -> `{ items: [ { id, reason, requested_at, expires_at } ] }` (open ones only; never the staff member's name or e-mail).
* `POST /v1/tenants/{t}/support-access/requests/{id}/allow` (2nd factor, like `/support-access/approve`) -> `{ decided: "allowed", require_ok, approved_until }`.
* `POST /v1/tenants/{t}/support-access/requests/{id}/decline` -> `{ decided: "declined", require_ok, approved_until? }`.
* 404 when the request is not open any more (decided, ended, or another workspace's).

## Today
A "Needs you" item for the Owner while a request is open: `kind: "support_asks"`, `agent: "followup_desk"`, `customer: "Stack19 support"`, `ref: ""`, `target: { type: "support_access", id: <the workspace id> }` (new target type; open Settings, Privacy, Support visits), `summary` in English: "Stack19 support asks to look at your account to help you. Open Settings, Privacy, Support visits to allow it (for 30 minutes) or say not now." It disappears when decided or after 24 hours.

## Logs
The ask, the yes and the no are in the workspace's own activity log (`support_access.requested`, `.approved`, `.declined`) and the ask is in the staff log. The staff log line of the ask is NOT shown to the Owner as "support viewed your account": only a real view is.

## The e-mail to the Owner (16 Dec 2026, migration 998230; `SUPPORT_ASK_EMAIL`, worker, off by default)
When a request is made, the worker e-mails the workspace Owners' CONFIRMED sign-in addresses ONCE: that Stack19 support asks to look, the staff reason (already checked clean), that nothing opens until they choose Allow (30 minutes) or Not now, that it ends by itself within a day, and a link to the workspace's Today page where the item stands. No customer data. `admin.access_requests.mailed_at` records it; `public.scheduler_support_asks_due(limit)` and `public.scheduler_support_ask_mark(request)` are the worker's only. A failed send is not marked and is retried; no confirmed address means nothing is sent and the Today item is the only notice. The web needs nothing.
