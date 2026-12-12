# "Get help": a shop writes to Stack19 from inside the app

Off unless the API has `HELP_TICKETS=on` (every route then answers 404). Migration `20261231997960_help_tickets.sql`. Owner or Admin; no second factor. Works while a workspace is read-only. Nothing is e-mailed or messaged.

| Call | Answer |
|---|---|
| `POST /v1/tenants/{t}/support/help` `{topic, message}` | `201 {ticket}` |
| `GET /v1/tenants/{t}/support/help` | `{items: [{id, topic, state, created_at, last_message_at}]}`, the one last written on first, 50 at most |
| `GET /v1/tenants/{t}/support/help/{id}` | `{ticket}` |
| `POST /v1/tenants/{t}/support/help/{id}/messages` `{message}` | `201 {ticket}` |

`ticket` = `{id, topic, state, created_at, last_message_at, messages: [{id, from: "shop" | "stack19", body, at}]}`.

- `topic`: `calls`, `messages`, `billing`, `setup`, `other`. `message`: 1 to 1,000 characters; line breaks are fine.
- `state`: `open` (the shop wrote last), `answered` (we wrote last), `closed`.
- Never shown to the shop: internal notes, and which of us wrote.
- Errors: `403` Sales and Viewers; `404` not this workspace's ticket; `409 help_closed`; `409 too_many_open` (ten open requests); `422 sensitive_field_refused` `{fields: ["message"]}` (a card, PAN or Aadhaar number, never echoed; a number written with `+` is a phone number); `429 rate_limited` (five new requests, or twenty messages, in an hour); `503 support_requests_unavailable`.

## Staff side
The ticket is in the existing queue: channel `app`, subject `Help: <topic>`. The shop's words are messages of kind `request` with `staff: null`. A **reply** (not a note) on such a ticket is read by the shop, and its `delivered` is `true`. The shop is not told by e-mail or message that an answer is there.

## Two switches
`HELP_TICKETS=on` opens the routes. **The operator must also run `select app.operator_set_help_tickets(true);` once**: until then the database refuses to write, so an Owner calling it directly cannot either. With the API on and the database closed, writing answers `503 support_requests_unavailable`.

## Removing what a shop typed
The shop's own words become `[removed]` (the author's id goes too): when the workspace is erased; when the account that wrote them is deleted; for one ticket with `select app.operator_redact_ticket('<ticket>', '<reason>');`; and by the daily purge **12 months after the ticket is closed**. Our replies and notes stay: staff must not copy a shop's details into them.

## Still to build in the web (C2)
- The shop: a "Get help" page or panel (list, one request, write again). Show it only when the list call does not answer 404.
- Staff: `apps/web/lib/staff/types.ts` must accept the message kind `request` and label it as the shop, not "Staff"; the "Saved on the ticket, not sent" line applies only where `delivered` is false.
