# "Have us set it up" (support requests), 5 Dec 2026

The button on every connector card: the shop's Owner or Admin asks Stack19's team to connect that tool for them. Off unless `SUPPORT_REQUESTS=on` (every route answers 404). Migration `20261231997830_support_requests.sql`. Nothing is sent from this path: no e-mail, no message.

| Call | Answer |
|---|---|
| `POST /v1/tenants/{t}/support/requests` `{tool, note?}` (Owner or Admin; no second factor) | `201 {request: {id, tool, state: "open", created_at}}`; `200 {request, exists: true}` when that tool already has an OPEN request (nothing new is made); `429 rate_limited` (`Retry-After: 3600`) after 5 requests in an hour for the workspace; `422 sensitive_field_refused` `{fields: ["note"]}` when the note shows an ID or card number or a health word (never echoed); `422` for a tool that is not on the list, a note over 300 characters or an unknown field; `403` for Sales and Viewers; `503 support_requests_unavailable` when the data layer answers something unexpected |
| `GET /v1/tenants/{t}/support/requests` (Owner or Admin) | `{items: [{id, tool, state: "open" \| "done", created_at, closed_at}]}` newest first (50 at most; never the note, never contact data) |

`tool` is one of: website, missed_calls, meta, click_to_whatsapp, indiamart, email_forward, google_ads, sheets, files, whatsapp, hubspot, zoho_crm, leadsquared, selldo, pipedrive, freshsales, kylas, bitrix24, salesforce, google_sheets, airtable, notion, google_calendar, calendly, calcom, outlook, google_contacts, webhooks, developer_api (the Connectors page's ids without their in/out prefix).

**Where it lands (for our team):** a ticket of channel `app` in the existing admin support queue (`admin.support_tickets`, the list the Overview counts), subject "Set up <tool>", with the shop's note as the first message of the thread (kind `request`, no staff behind it). The shop's phone is read from the workspace when staff open it; it is never copied into the ticket. A ticket closed by staff shows as `done` in the shop's list. The web page for staff needs only to show the channel `app` and the `request` message kind.
