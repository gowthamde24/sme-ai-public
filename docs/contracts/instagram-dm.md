# Contract: Instagram DMs (C1 -> C2), 1 Dec 2026

**State, 1 Dec (evening):** the database (migrations `20261231994700` to `...994900`) and the API are built on `c1/cashfree`, tested against an in-memory Meta. Nothing has run against Meta. Nothing is on staging. Off everywhere: `INSTAGRAM_CONNECT` (API; needs `META_LEADS_CONNECT=on`), and the web's `META_CONNECT_SCREENS` covers the card. The same workspace list as Facebook applies (`META_CONNECT_TENANTS`).

**How the web knows what to draw:** `GET /v1/tenants/{t}/meta-connect` -> `{facebook: true, instagram: true | false}` (404 for a workspace the features are not for). Draw the Instagram card only when `instagram` is `true`; otherwise "coming soon".

## Routes (prefix `/v1/tenants/{t}/instagram`; every route 404 while off or for a workspace not on the list)
* `GET ""` (Owner, Admin) -> `{state: "not_connected" | "connected" | "needs_attention", account: {username} | null, problem: null | "permission_removed" | "expired" | "not_professional" | "messages_access_off", last_message_at: "…" | null, conversations_7d: 0}`. (There is no `not_available` state: that is the 404. `account.username` may be `""`.) Today the API produces only `permission_removed` and `expired`; draw all four.
* `POST /connect` `{consent: true}` (Owner, Admin; second factor if on) -> `{authorize_url}`. 422 `instagram_consent_required`; 429 `instagram_try_later`.
* `GET /accounts` (Owner, Admin) -> `{items: [{id, name, selected}]}`; `name` is the Instagram username. 409 `instagram_signin_expired` | `instagram_not_connected`.
* `POST /accounts/{id}/select` (Owner, Admin; second factor if on) -> the `GET ""` answer. 409 `instagram_signin_expired` | `instagram_account_unavailable` | `instagram_no_messaging` | `instagram_taken` | `instagram_disconnect_first` | `instagram_permission_missing`; 502 `instagram_unavailable`; 503 `instagram_secret_unavailable` | `instagram_receiving_unavailable`.
* `POST /disconnect` (Owner, Admin) -> the `GET ""` answer (`not_connected`). Conversations already received stay.
* `POST /conversations/{lead_id}/reply` (Owner, Admin, Sales) `{text, key}` -> `{reply_id, status: "sending" | "sent" | "failed" | "unknown", failure: null | "token" | "permission" | "rate" | "refused" | "unreachable" | "secret_store" | "no_token" | "error"}`.
  * `key`: a UUID the screen makes ONCE per message. Pressing Send again with the same key never sends twice; it answers what happened.
  * `unknown`: Instagram may or may not have it. Never offer a one-tap resend; say "We could not confirm it was sent. Check Instagram before sending it again."
  * `text`: at most 1,000 UTF-8 BYTES (about 330 Telugu letters): count bytes, not letters. 422 `instagram_too_long`.
  * 404 (no such lead); 403 `workspace_read_only`; 409 `instagram_not_connected` | `instagram_no_conversation` | `contact_stopped` | `sending_switched_off` | `instagram_window_closed`; 429 `instagram_too_many`. Show `error.message`.

**Whose sign-in:** only the member who signed in sees that sign-in's accounts (`GET /accounts`) and chooses one; another Owner or Admin gets `instagram_signin_expired`. A granted Page that Meta's Page list leaves out is read by id (the lead ads rules, meta-lead-ads.md, change of 1 Dec) and can be chosen only when Meta lets its token read the Page's Instagram conversations. A workspace taken off the list can still disconnect.

## The return from Meta (the web builds this page, like Facebook's)
Meta sends the browser to the WEB page `/integrations/instagram/return?code=…&state=…` (or `?error=…`). That page, signed in, calls `POST /v1/integrations/instagram/finish` `{state, code, error}` -> `{tenant_id: "…" | null, result: "connected" | "denied" | "missing_permission" | "not_professional" | "expired" | "error"}` and then goes to that workspace's integrations page with `?instagram=<result>`. Only the person who started the sign-in can finish it. `connected` means signed in: show the account list (`GET /accounts`).

## Screens
1. Not available: "coming soon", no button.
2. Not connected: what will happen, a consent tick, "Connect Instagram". Say what the shop needs: an Instagram professional account linked to a Facebook Page, with "Allow access to messages" switched on in the Instagram app.
3. Connected: the username, last message, Disconnect.
4. Needs attention: the problem in plain words and "Connect again".

## Chats
`GET /conversations` and `GET /conversations/{lead_id}` now carry `channel: "whatsapp" | "instagram"` on each conversation, the thread and each message. For an Instagram conversation: **`phone` is `null`** (show the name; no call or WhatsApp button), `assistant_enabled` is always `false` (the assistant sends nothing on Instagram: hide that switch), `handled_by` is `needs_you` or `done`. Outgoing Instagram items: `status` `sending | sent | failed | unknown`, `reason` the failure word, `source` `owner` (sent from here) or `instagram_app` (typed in the Instagram app), `not_sent` is `null`. The composer posts to the Instagram reply route above, not to WhatsApp; no templates, no photos. When `window_open` is false the composer is closed with "Instagram allows a reply only within 24 hours of their message". The chats routes are the existing ones, so they appear only where Chats is on.

A conversation also appears in Instant leads with source `instagram_dm`. Enquiries may now have `channel: "instagram"` (a person pasting an enquiry still chooses among the four old ones).

## Rules
A message in is stored before Meta is answered; the same one twice is kept once. "STOP" (the same words as WhatsApp) stops the person in the same step. A message the customer deletes on Instagram is deleted here. An Instagram message is NOT permission to call or WhatsApp anybody. Phone numbers and e-mail addresses inside the words are taken out of the stored enquiry. Nothing is sent by itself in this version.

## Settings (names only)
`INSTAGRAM_CONNECT=on|off` (API and worker) and `META_INSTAGRAM_CONFIG_ID` (API: Instagram's OWN Facebook Login for Business configuration; it must differ from the lead ads and WhatsApp ones). Everything else is Facebook lead ads' (`META_LEADS_APP_ID`, `_APP_SECRET`, `_VERIFY_TOKEN`, the secret store, the worker account, `META_CONNECT_TENANTS`). Tokens live only in the secret store (`sme-ws-<workspace>-conn-instagram`, `…-instagram-signin`). **Before switching on, check that the API's existing permission to create, read and delete the lead ads secrets also covers these two names**; if it does not, the change needs the owner's yes.

## What Meta needs (from its public documentation, read 1 Dec 2026; unverified until a real run)
* Configuration permissions: `instagram_basic`, `instagram_manage_messages`, `pages_manage_metadata`, `pages_messaging`, `pages_show_list`. The API keeps nothing unless all five are given. (Meta's Messenger Platform webhook page asks `pages_messaging` to subscribe a Page to `messages`; its Instagram page does not list it.) `/me/accounts` returning `instagram_business_account` may also need `pages_read_engagement`.
* The app dashboard's webhook for object **Instagram**, field `messages`, at the SAME callback address and verify token as lead ads (`…/v1/webhooks/meta-leads`). Echoes of the business's own messages come with the same field.
* The web return address `https://<web>/integrations/instagram/return` in the app's valid OAuth redirect addresses.
* The Instagram account: professional, linked to the Page, "Allow access to messages" on. While the app has only Standard Access, messages can be sent only to people who have a role on the app.
* App Review (Advanced Access) before any other business.

## Known limits
* **Open before any release: the workspace data export does not yet include Instagram conversations' sent replies or the Instagram connection** (the messages received are enquiries and are in it). It needs a small database function.
* A Page used by both lead ads and Instagram has one subscription; each subscribe names both. A second Facebook sign-in for the other feature may change what the first token may do: check both after connecting the second.
* The data-deletion status address reports on lead ads' clean-up; Instagram's tokens are deleted in the same request and again by the worker until done.
* The daily check makes a missing subscription again; it cannot yet tell that "Allow access to messages" was switched off in the Instagram app.
