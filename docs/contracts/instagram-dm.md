# Contract: Instagram DMs (C1 -> C2), 1 Dec 2026. Contract first: nothing is built. Flags off everywhere (`INSTAGRAM_CONNECT` in the API; the web's `META_CONNECT_SCREENS` covers the card). Never run against Meta; what Meta requires is in meta-lead-ads.md section 8.

## Routes (prefix `/v1/tenants/{t}/instagram`; Owner or Admin; every route 404 while the flag is off)
* `GET ""` -> `{state: "not_available" | "not_connected" | "connected" | "needs_attention", account: {username} | null, problem: null | "permission_removed" | "expired" | "not_professional" | "messages_access_off", last_message_at: "…" | null, conversations_7d: 0}`
* `POST /connect` `{consent: true}` -> `{authorize_url}`. Meta sends the person back to the integrations page with `?instagram=connected|denied|missing_permission|not_professional|expired|error`.
* `GET /accounts` -> `{items: [{id, name, selected}]}`; `POST /accounts/{id}/select` -> the `GET ""` answer.
* `POST /disconnect` -> the `GET ""` answer (`not_connected`). Conversations already received stay.

## Screens
1. Not available: "coming soon", no button.
2. Not connected: what will happen, a consent tick, "Connect Instagram". Say what the shop needs: an Instagram professional account linked to a Facebook Page, with "Allow access to messages" switched on in the Instagram app.
3. Connected: the username, last message, Disconnect.
4. Needs attention: the problem in plain words and "Connect again".

## Messages
Conversations appear in Chats with `channel: "instagram"` and in Instant leads with source `instagram_dm`. Replies: a draft the owner sends (held by default; nothing is sent by itself in this version); only inside Meta's 24-hour window after the customer's last message; after it the composer is closed with "Instagram allows a reply only within 24 hours of their message".
