# WhatsApp coexistence: the shop keeps the Business app on its phone

Off unless the API has `WHATSAPP_COEXISTENCE=true`. Migration `20261231998030_whatsapp_phone_messages.sql`.

## Off (default)
Connect offers a Cloud API number only: `onboarding_types: ["cloud_api"]`, and `POST /whatsapp/connect` with `coexistence` or `is_on_biz_app` answers `409 whatsapp_coexistence_off`. Meta's window is told not to offer the phone app (v5: `features: [{name: "whatsapp_business_app_onboarding", enabled: false}]`; v5 offers it by default). A number Meta itself says is in the phone app (`is_on_biz_app`) is refused as well. Meta's echoes and account events are ignored.

## On
Such a number is never registered again (Meta did it in the phone app). A link that was not finished (`platform_type` is not `CLOUD_API`) is not shown as connected.

| What Meta sends | What happens |
|---|---|
| `smb_message_echoes` (sent from the phone) | Kept for a customer with a WhatsApp conversation here (they wrote, or we wrote) and shown in it (`source: "phone"`, `status: "sent"`). For any other number only a keyed hash and the time are kept for two days: removed by the daily privacy purge, and with the workspace when it is erased. |
| the same, `edit` / `revoke` | The kept message changes / shows `[message deleted]`. |
| `account_update` `ACCOUNT_OFFBOARDED` | The account is switched off. |
| `ACCOUNT_RECONNECTED` | Switched on again, only if offboarding is why it was off. |
| `PARTNER_REMOVED` | The account is switched off. |

**The assistant and the phone.** For four hours after the shop writes from its phone in a conversation, the automatic reply and the away reply say nothing there, and a message that arrives in that time is never answered by itself later. The chat shows `handled_by: needs_you` while the customer's message is the newest. What was said from the phone is given to the model as the shop's turns.

**Not covered.** A customer's first message can still be answered by the assistant before anyone picks up the phone. A draft already waiting for approval stays waiting. Today's "enquired again" items do not yet count a reply from the phone.

## Not built: copying history and contacts
Meta can send up to six months of chats and the phone's contact list, if asked within **24 hours** of connecting, once. Nothing here asks, so nothing is copied. A shop that wants it later has to disconnect and connect again. Meta's page also says a shop whose data is not copied within 24 hours "must be offboarded"; whether the connection really stops when nobody asks is not known until a real number has been connected for a day. Building it needs a decision first: the phone's contacts and chats include people who are not customers.

## A business's own Meta app
When a notification is signed with a secret from `WHATSAPP_APP_SECRETS`, an account event must name the signed account and an echo must be for one of its numbers.

## Meta's side
- Tech Provider (or Solution Partner) is required for coexistence.
- Subscribe the app's webhook to `smb_message_echoes` and `account_update` as well as `messages`.
- Embedded Signup v4 opts in with `featureType: "whatsapp_business_app_onboarding"`; v5 offers it by default.
- The phone app must be version 2.24.17 or newer. Meta may drop the connection after about 14 days without the phone, about 30 for linked devices (`PRIMARY_INACTIVITY`, `COMPANION_INACTIVITY`).

## Not tested against Meta
Everything above is written from Meta's documentation (read 11 Dec 2026). It needs a real number: the signup window's coexistence screens, the real shape and timing of echoes, edits and deletions, the account events, and whether the app's own sends are ever echoed back.

## Who wrote each message, and moving a number (23 Dec 2026, migrations 20261231998710 and 20261231998720)
- `GET /conversations/{lead_id}`: every item has `by`: `customer` (what they wrote) | `assistant` (written by the assistant, no person edited it: a draft a person only approved stays `assistant`) | `owner` (typed by a member, Owner, Admin or Sales, or an assistant draft a person edited; an Instagram reply sent from Stack19) | `phone` (typed in the shop's own app: the WhatsApp Business phone app, or the Instagram app) | `system` (e.g. a visit reminder). Outgoing items also have `by_you` (true only for `owner` when the caller typed or last edited it). No name or person id.
- `GET /conversations`: each row has `last_by`, the `by` of the newest outgoing message once it is SENT (null when nothing went out, or while the newest one still waits for approval or is queued). `handled_by: "assistant"` means "no person is needed now", NOT "the assistant answered": a client shows "answered by the assistant" only from `last_by`.
- Both reads have `auto_reply_available` (boolean): whether automatic replies can be sent at all. It is the API's AUTO_REPLY_ENABLED, which must have the same value as the worker's (the worker sends them); unset means false.
- The customer's history (customer-timeline.md) shows the phone app's messages as `message_out` lines (target `phone_message`).
- A number connected in a workspace whose account is NOT active (disconnected, or connected and never switched on) can be connected in another workspace: Meta's sign-up proves the new workspace controls it and the connect takes it over. The old account keeps its chats and says `number_moved: true` (`GET /whatsapp/account`), never which workspace has it; its "Switch on" is refused (409 `whatsapp_state`) and only a new Meta sign-up there claims the number back, by the same rule. A number another workspace has ACTIVE is still refused. Our app is never unsubscribed from a Meta account while another workspace receives through it (not after a refused connect, not on disconnect), and a moved account's template routes answer 409 `whatsapp_not_configured` (migration 20261231998725).
