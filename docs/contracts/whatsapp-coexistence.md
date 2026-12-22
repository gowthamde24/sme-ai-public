# WhatsApp coexistence: the shop keeps the Business app on its phone

Off unless the API has `WHATSAPP_COEXISTENCE=true`. Migrations `20261231998030_whatsapp_phone_messages.sql` and `20261231998700_wa_phone_sync_requests.sql`.

## Off (default)
Connect offers a Cloud API number only: `onboarding_types: ["cloud_api"]`, and `POST /whatsapp/connect` with `coexistence` or `is_on_biz_app` answers `409 whatsapp_coexistence_off`. Meta's window is told not to offer the phone app (v5: `features: [{name: "whatsapp_business_app_onboarding", enabled: false}]`; v5 offers it by default). A number Meta itself says is in the phone app (`is_on_biz_app`) is refused as well. Meta's echoes and account events are ignored.

## On
Such a number is never registered again (Meta did it in the phone app). A link that was not finished (`platform_type` is not `CLOUD_API`) is not shown as connected.

| What Meta sends | What happens |
|---|---|
| `smb_message_echoes` (sent from the phone) | Kept for a customer with a WhatsApp conversation here (they wrote, or we wrote) and shown in it (`source: "phone"`, `status: "sent"`). For any other number only a keyed hash and the time are kept for two days: removed by the daily privacy purge, and with the workspace when it is erased. |
| the same, `edit` / `revoke` | The kept message changes / shows `[message deleted]`. |
| `account_update` `ACCOUNT_OFFBOARDED` | The account is switched off (`disconnect_reason: "offboarded"`). |
| `ACCOUNT_RECONNECTED` | Switched on again, only if offboarding is why it was off. |
| `PARTNER_REMOVED` | The account is switched off (`disconnect_reason: "removed"`). |
| `history`, `smb_app_state_sync` | Dropped. See below. |

`GET /v1/tenants/{t}/whatsapp/account` has `disconnect_reason`: `offboarded`, `removed` or `null` (it is on, or an Owner switched it off; a workspace with no account yet has no such field). With a reason the web can say "WhatsApp disconnected this number. Connect again."

**The assistant and the phone.** For four hours after the shop writes from its phone in a conversation, the automatic reply and the away reply say nothing there, and a message that arrives in that time is never answered by itself later. The chat shows `handled_by: needs_you` while the customer's message is the newest. What was said from the phone is given to the model as the shop's turns.

**Not covered.** A customer's first message can still be answered by the assistant before anyone picks up the phone. A draft already waiting for approval stays waiting. Today's "enquired again" items do not yet count a reply from the phone.

## The two requests after connecting (migration 20261231998700)
Meta: after onboarding you have **24 hours** to synchronise the phone's contacts and its chats, each step **once**; otherwise the shop "must be offboarded" and sign up again. So we ask, and we do not take the answer.

**What we ask**, in this order, with the platform token:

```
POST https://graph.facebook.com/{version}/{phone_number_id}/smb_app_data
{"messaging_product": "whatsapp", "sync_type": "smb_app_state_sync"}     the contacts
{"messaging_product": "whatsapp", "sync_type": "history"}                the chats
-> {"messaging_product": "whatsapp", "request_id": "..."}
```

Right after Connect, in the background (it cannot fail or slow the connect); what is still missing is asked for by the worker on every tick, until 23 hours after connecting. **The worker needs `WHATSAPP_COEXISTENCE=true` as well**; without it there is only the one try after Connect. The time, and Meta's `request_id` (for Meta's support), are kept in `integrations.whatsapp_accounts`; never in a log.

**Once only.** The database hands out one request at a time and writes `*_sync_asked_at` before Meta is asked; two workers never get the same one.

| What happened | Then |
|---|---|
| Meta took it, or answered `2593109` (the shop does not share its chats: a normal answer) | `*_sync_at` is set. Never asked again. |
| Meta refused it (an error of Meta's own), or no connection was made | Asked again after 2, 4, 8 ... at most 60 minutes. The chats wait for the contacts. |
| Asked, and no answer known: the process died, the answer timed out or could not be saved, a gateway error | Meta may have taken it, so it is **not** asked again. The chats are asked for ten minutes later. |
| Meta took the number off (`ACCOUNT_OFFBOARDED`, `PARTNER_REMOVED`), or another number or account is connected | The marks go; the next connection starts fresh. |

Accounts with no known answer (a person decides; disconnecting in the phone app and connecting again starts fresh):
`select tenant_id from integrations.whatsapp_accounts where (contacts_sync_asked_at < now() - interval '10 minutes' and contacts_sync_at is null) or (history_sync_asked_at < now() - interval '10 minutes' and history_sync_at is null);`

**What we never receive.** The phone's contacts and chats include people who are not customers. The Meta app must stay **unsubscribed** from the webhook fields `history` and `smb_app_state_sync`. If they come all the same, the webhook checks the signature, answers 200 and drops them: only "dropped history: 1" is logged. Only notifications within the ordinary 3 MB are read: anything over 3 MB is refused with 413 as before, before its signature is checked. If the test with a real number shows we must subscribe to these two fields after all, reading larger bodies comes back as its own reviewed change.

**Not proven, only a real number can show it:** that asking without being subscribed meets Meta's rule (Meta's page says to subscribe, "otherwise you will miss important webhooks", and not what else happens); what Meta answers to a second or a late request; whether `2593109` can be the answer to the request itself (Meta's page shows it in a `history` notification only); that a 5xx with an error of Meta's own means "not taken".

**Test plan with a real number (more than 24 hours)**
1. Check in Meta's dashboard that `history` and `smb_app_state_sync` are not subscribed. The API and the worker have the switch on.
2. Connect a number that is in the WhatsApp Business app; choose **not** to share chats. Within a minute both `*_sync_at` marks are set, and the log says "settled" twice.
3. The log has no "dropped" line and no contact was added in the workspace.
4. Send and receive in both directions at once, after 1 hour, after 25 hours and after 72 hours; the account stays `active`, `disconnect_reason` stays null, and the phone app still lists the platform under Settings, Account, Business Platform.
5. Disconnect in the phone app: `disconnect_reason` is `removed` and the marks are gone. Connect again, this time sharing the chats: both marks are set again. Repeat steps 3 and 4.
6. Once, with the worker's switch on and the API's request made to fail (for example a wrong token on a test system): the worker asks after 2 minutes.

## A business's own Meta app
When a notification is signed with a secret from `WHATSAPP_APP_SECRETS`, an account event must name the signed account and an echo must be for one of its numbers.

## Meta's side
- Tech Provider (or Solution Partner) is required for coexistence.
- Subscribe the app's webhook to `smb_message_echoes` and `account_update` as well as `messages`. **Not** to `history` or `smb_app_state_sync`.
- Embedded Signup v4 opts in with `featureType: "whatsapp_business_app_onboarding"`; v5 offers it by default.
- The phone app must be version 2.24.17 or newer. Meta may drop the connection after about 14 days without the phone, about 30 for linked devices (`PRIMARY_INACTIVITY`, `COMPANION_INACTIVITY`).

## Not tested against Meta
Everything above is written from Meta's documentation (read 11 Dec 2026; the two requests 22 Dec 2026). It needs a real number: the signup window's coexistence screens, the real shape and timing of echoes, edits and deletions, the account events, and whether the app's own sends are ever echoed back.
