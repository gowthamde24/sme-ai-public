# Admin console: the inbox (contact messages and early-access entries), C1, 13 Dec 2026

Base `/v1/admin`; owner and support only (finance and viewer: 403). Everything below except the existing `GET /contact-requests` is behind `ADMIN_ACTIONS` (off = 404); that list stays under `ADMIN_CONSOLE` and is richer while `ADMIN_ACTIONS` is on. Migration `20261231998021`. No fresh authenticator code (notes-level); every action is one audit row, every read of a person's details is one.

## Contact messages ("Talk to us")
| Route | Answer |
|---|---|
| `GET /contact-requests?status=all\|new\|replied\|closed&limit=` (limit up to 200, no paging) | `{items:[Row], counts:{new, replied, closed}, next_cursor: null}` newest first |
| `GET /contact-requests/{id}` | `{request: Row + {message}, ticket: TicketRow\|null, replies:[{id, at, staff:{id,name}, subject, body, delivered}], notes:[{id, at, staff:{id,name}, body}]}` (audited read) |
| `POST /contact-requests/{id}/reply` `{subject (3-140), body (1-4000)}` | the detail. Saved first, then e-mailed from support@ (the API's MAIL_REPLY_TO), then marked: `delivered` per reply. The status becomes `replied` only when it was sent; a failed one stays on the item with `delivered: false` (send again). `409 no_email` when the person gave only a phone number. |
| `POST /contact-requests/{id}/notes` `{body (1-1000)}` | the detail (staff only, never sent) |
| `POST /contact-requests/{id}/close` `{note (1-1000)}` | the detail; `closed`; `409 already` |
| `POST /contact-requests/{id}/reopen` | the detail; `replied` if it has a sent reply, else `new`; `409 already` when it is not closed |
| `POST /contact-requests/{id}/ticket` `{tenant_id}` | `{ticket_id, ticket}`: a support ticket for THAT business (a ticket needs a business; staff pick it with search). Subject "Website message TQ-XXXXXXXX", a staff note that points back; the visitor's words are not copied. `409 already` |

`Row = {id, reference, name, phone, email, business_kind, topic (same as business_kind), language: null (not stored), preview (first 140 characters at a word, with …), status, created_at, last_action_at, ticket_id, handled_by:{id,name}|null, good_time, call_ok}`. `message` is the form's one free-text field (at most 300 characters). `page` is not stored.

## Early access
| Route | Answer |
|---|---|
| `GET /early-access-inbox?status=all\|new\|reached\|set_up\|closed&limit=` (up to 200) | `{items:[{id, name, business_type, city, language, created_at, hello_sent, status, has_email, has_phone, last_action_at}], counts:{new, reached, set_up, closed}, next_cursor:null}`. Never a phone or e-mail. |
| `GET /early-access-requests/{id}` | `{request:{id, name, business_type, city, language, created_at, status, phone, email, ad_tick, marketing_ok}, replies, notes}`: the ONLY place with the contact details (audited) |
| `POST /early-access-requests/{id}/reply` `{subject, body}` | the detail; a sent reply moves `new` to `reached`; `409 no_email` |
| `POST /early-access-requests/{id}/notes` `{body}` | the detail |
| `POST /early-access-requests/{id}/status` `{status}` and `/delete` | as in admin-console-plus.md |

The thread (replies and notes) lives in `admin.inbox_items`: staff-typed words only, removed with the entry (cascade) by a deletion on request or the 12-month purge.
