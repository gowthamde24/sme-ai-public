# Contract: privacy requests and grievances for staff (C1 -> C2, 16 Dec 2026; migration 20261231998270)

What existed: a person who is not signed in can send a grievance or a privacy request (access, correction, erasure, withdraw consent, complaint, other) on the public form; 30 days to answer (`privacy.public_grievances`). Until now only the operator could read or close one, in SQL. A workspace's own grievances (`privacy.grievances`) are answered by that workspace's Owner (their customers' data); staff only SEE them. Deleting an account or workspace keeps its own waiting period and its own worker: **nothing here executes a deletion or an export early**.

Staff roles: **owner and support** (finance gets 403 `forbidden`; a shop owner who is not staff 403 `not_staff`). Every read of a person's data and every change is in the staff log (`admin.audit`: actions `privacy_read`, `privacy_update`, `waitlist_remove`; reason code `privacy_request`; target = the reference, e.g. `GR-2026-000012`).

`days_left` = whole days to the answer date on the India calendar; **negative = overdue**; `overdue` is true only while the request is still open.

## GET /v1/admin/privacy/grievances?status=open|overdue|all&limit=50&cursor=
Oldest answer date first. No name, no contact, no text. `limit` 1 to 100; a bad `status` or `cursor` is 422.

    { "items": [ { "id": "<uuid>", "reference": "GR-2026-000012", "kind": "erasure", "status": "received", "language": "te" | null,
                   "received_at": "<iso>", "due_at": "<iso>", "days_left": -2, "overdue": true } ],
      "next_cursor": "<opaque>" | null }

`kind`: access | correction | erasure | withdraw_consent | complaint | other. `status`: received | acknowledged | in_progress | resolved | rejected.

## GET /v1/admin/privacy/grievances/{id}
One case for the detail view. **Name and contact are masked** ("R••• K••••", "r•••@example.test", a phone keeps its last digits); the text the person wrote (`details`) is shown. **The read is logged.** 404 for an unknown id.

    { ...the row above, "name": "R••• K••••", "contact": "r•••@example.test", "details": "<what they wrote>", "closed_at": "<iso>" | null, "resolution_note": "<text>" | null,
      "events": [ { "at": "<iso>", "kind": "opened" | "status", "note": "<text>" | null } ] }

`events` is the staff log of THIS case, newest first (who is never shown): `opened` = somebody read it, `status` = a step was recorded (the note is the step's note).

## POST /v1/admin/privacy/grievances/{id}/open   `{ "reason_text": "To answer the person by e-mail" }` (3 to 300 characters)
The same case with the name and the contact IN CLEAR (to write back to the person). The reason is required (422 `reason_required`) and goes into the staff log. Answer: the detail shape with `name` and `contact` unmasked and without `events`.

## POST /v1/admin/privacy/grievances/{id}/status   `{ "status": "acknowledged"|"in_progress"|"resolved"|"rejected", "note": "<text, 3 to 300 characters>" }
**The note is required to close** (`resolved` or `rejected`; otherwise 422 `validation_error`). The order only goes forward: received -> acknowledged -> in_progress -> resolved | rejected; a closed request stays closed; anything else is **409 `step_not_possible`** ("That step cannot follow the current one. A closed request stays closed."). The same step again is a quiet no-op (`changed: false`).

    { "id": "<uuid>", "reference": "GR-2026-000012", "status": "resolved", "due_at": "<iso>", "days_left": 5, "closed_at": "<iso>" | null, "changed": true }

The API does not write to the person: the answer goes by e-mail from the staff member's own mailbox (the contact is in clear after `open`).

## GET /v1/admin/privacy/requests?limit=100
The platform's open privacy queues in one read (each list oldest first; `limit` 1 to 200):

    { "grievances": [ <the list row above> ],
      "workspace_grievances": [ { "id", "tenant_id", "business_name", "kind", "status", "received_at", "due_at", "days_left", "overdue" } ],
      "deletions": [ { "id", "kind": "account"|"workspace", "status": "scheduled"|"blocked", "tenant_id": "<uuid>"|null, "business_name": "<text>"|null, "requested_at", "execute_after", "days_left", "blocked_reason": "sole_owner"|"internal"|null } ],
      "exports":   [ { "id", "scope": "person"|"workspace", "status": "queued"|"running", "tenant_id": "<uuid>"|null, "requested_at" } ],
      "erasures":  [ { "id", "scope", "status", "tenant_id", "business_name", "requested_at", "execute_after" } ],
      "counts": { "grievances_open", "grievances_overdue", "workspace_grievances_open", "deletions_waiting", "exports_running", "erasures_open" } }

Read only. A deletion's `days_left` is the waiting period still to run (7 days from the request); the worker executes it, never the console. No names, no e-mails, no content.

## POST /v1/admin/privacy/waitlist/remove   `{ "contact": "person@example.com or +91 98765 43210", "reason_text": "They asked on the grievance form" }`
**Owner staff only** (support 403 `forbidden`). Erases the waitlist entry of a person who asked (grievance kind `erasure`), whatever the case of the address or the punctuation of the number. The per-action authenticator code applies when the owner has that switched on (403 `second_confirm_required`; it is OFF by default since 14 Dec). Reason required (422 `reason_required`). The log records THAT it happened and why, never who; the count goes to the removal tally.

    { "removed": 1 }     // 0 when nobody matched: a plain zero, not an error

## Not built here (on purpose)
* Executing an account or workspace deletion, or an erasure of a contact/company, early: they keep their waiting periods and run from the customer's own Settings (Owner, authenticator) and the worker.
* A person's export: it is the signed-in person's own download. For a person who is NOT signed in (a waitlist entry) the answer to an access request is the early-access list the console already has; no new export route.
* Sending the outcome to the person: manual, from the staff member's mailbox.
