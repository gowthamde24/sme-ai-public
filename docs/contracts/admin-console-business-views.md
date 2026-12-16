# Admin console: business views (calls, diagnosis, Customer 360, deadlines), C1, 13 Dec 2026

Base `/v1/admin`; owner and support; switch `ADMIN_ACTIONS` (off = 404); migration `20261231998022`. **Read-only and metadata only: never audio, a transcript, a call summary, a captured answer or a message text. A customer's name and number come masked.** Like the support view, every business route needs `?access_id=` of an open access with a reason (15 minutes, the shop sees it): a missing `access_id` is `422`, a wrong or expired one `403 access_required`. Every read is one audit row.

| Route | Answer |
|---|---|
| `GET /businesses/{t}/calls?access_id=&limit=&before_at=&before_id=&state=&direction=` (limit up to 100) | `{items:[CallRow], next:{before_at, before_id}\|null}` newest first |
| `GET /businesses/{t}/calls/{id}?access_id=` | `CallRow + {answered_at, ended_at, category, follow_up, ai_disclosed}` |
| `GET /businesses/{t}/diagnosis?access_id=` | `{answering, verdict_text, checks:[{key, ok, text}], last_failures:[CallRow] (5)}`; keys: workspace, read_only, paused_by_support, assistant_live, phone_number, inbound_on, number_held, credits |
| `GET /businesses/{t}/profile360?access_id=` | `{business, health:{answering, credits_low, paused, failed_payments_30d, last_call_at, open_tickets}, checklist:[{key, done, text}] (5), counts:{calls_30d, tickets_total}, controls}` (controls as in admin-console-plus.md) |
| `GET /businesses/{t}/timeline?access_id=&limit=&before_at=&before_key=` | `{items:[{at, kind: call\|ticket\|invoice\|note\|support_action, title, text, ref:{type,id}, amount_paise?, amount_text?}], next:{before_at, before_key}\|null}` newest first |

`CallRow = {id, at, direction, state, refuse_reason, end_reason, outcome, duration_s, cost_paise, cost_text, provider, language, simulated, customer (masked), customer_phone (masked)}`. There is no provider error code stored on a call: `state` failed or refused with `refuse_reason`, and `end_reason` (for example `error`), are what exist.

## Tickets
Every ticket row and thread (`GET /support/tickets`, `/support/tickets/{id}`, the answers of reply, status and assign) gains `respond_by` (urgent 1 hour, high 4 hours, normal 24 hours from the creation; changes with the priority) and `respond_in_minutes` (negative = late; null unless the ticket is waiting for OUR answer, status `open`: a waiting or closed ticket has no countdown; the time starts again when the shop writes again or the ticket is reopened). A thread also carries `reason_prefill: {reason_code: "support_ticket", reason_text: "Ticket: <subject>"}` for "Open business" (staff may change the words).

Not here: a credit-lot line in the timeline (the wallet table has no staff view yet); the "what it knows" panel; transcripts.

## Staff notices (worker, `STAFF_NOTICES=true`, migration 998023)
One short e-mail per kind per tick to the active staff owner account(s) (the same recipients as the Google cap alerts): "N new support requests have arrived (K urgent)" and "N support requests are within 15 minutes of the answer-by time or late". Counts only: never a name, a subject or a word of a customer. A ticket is announced once and warned about once; a failed send is tried again next tick. Contact messages and early-access entries keep their own notice to the hello inbox (`HELLO_EMAIL`; set it to support@ to get all in one mailbox). Production: `PROD_WORKER_STAFF_NOTICES=1` in the worker release. An urgent alert (Google cap, credential expiry) was already e-mailed to the owner accounts.
