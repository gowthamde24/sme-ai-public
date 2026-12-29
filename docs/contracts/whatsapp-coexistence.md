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
- An outgoing item that carried catalogue photos has `photos` (the count) and, additive since 23 Dec 2026, `media: [{position, thumb_url, url}]` in the order they were sent: signed links of the private catalogue bucket (320 px and 1280 px) made with the caller's own token, good for 10 minutes, each null when it could not be made. `media` is absent when the photos could not be read: the client then shows the count. Owner, Admin, Sales. A photo a CUSTOMER sent is kept only with `CUSTOMER_PHOTOS` on (`customer_photo`, docs/contracts/customer-photos.md); with no caption its item is the text `[image]`.
- The customer's history (customer-timeline.md) shows the phone app's messages as `message_out` lines (target `phone_message`).
- A number connected in a workspace whose account is NOT active (disconnected, or connected and left unswitched-on for more than 15 minutes: a workspace in the middle of connecting keeps it) can be connected in another workspace: Meta's sign-up proves the new workspace controls it and the connect takes it over. The old account keeps its chats and says `number_moved: true` (`GET /whatsapp/account`), never which workspace has it; its "Switch on" is refused (409 `whatsapp_state`) and only a new Meta sign-up there claims the number back, by the same rule. A number another workspace has ACTIVE is still refused. Our app is never unsubscribed from a Meta account while another workspace receives through it or is connecting to it (pending, last 15 minutes) (not after a refused connect, not on disconnect). "Switch on" (`POST /whatsapp/account/activate`) subscribes FIRST, then switches on: 409 `whatsapp_not_configured` when the account or its token is missing or the number moved; 502 `whatsapp_connect_refused` when Meta refuses (nothing changes: an account that is on stays on, one that is off stays off). A refused connect says only that the number is in use, never by whom, and a moved account's template routes answer 409 `whatsapp_not_configured` (migration 20261231998725).

- `GET /whatsapp/account` has `disconnect_reason` (migration 20261231998760): `by_owner` (an Owner switched the number off in Stack19) | `by_meta` (Meta told us the connection ended: `PARTNER_REMOVED` or `ACCOUNT_OFFBOARDED`; this includes a shop that disconnected inside its own WhatsApp Business app) | null (not switched off, or not known: every account switched off by an Owner before this migration, and a number that moved to another workspace: see `number_moved`). Set when it is switched off, cleared when it is connected or switched on again. Like `number_use`, absent when no number was ever connected (`configured: false`).

## "Is this a customer?" and "Not a customer" (23 Dec 2026, migration 20261231998730, v1)
- The number's use: `PUT /whatsapp/number-use {use: "business_only" | "shared"}` (Owner, Admin); `GET /whatsapp/account` has `number_use` (null = not answered: ask right after connecting). Not answered or `business_only`: chats work as before. A change affects NEW chats only; a new number starts unanswered.
- While the use is `shared`, a NEW WhatsApp chat carries `customer_check: "ask"` on `GET /conversations` rows and on the thread until a member answers. Until then NOTHING automatic goes to that person: every message no person typed or approved waits for a person's approval (`needs_approval`, reason `not_confirmed`), the automatic and away replies do not draft, the AI does not read the chat, follow-up rules skip it. A typed reply still goes. Existing contacts and leads from forms or calls are never asked.
- `POST /conversations/{lead_id}/customer` (Owner, Admin, Sales): "Yes" -> `{customer_check: "yes"}`; follow-ups the rules skipped start again, but only for a person who wrote within the last 7 days. No consent is recorded.
- A held message carries `reason: "not_confirmed"` on the outbox reads (approvals, message lists) with the sentence "Answer the question first: ...". This includes a message a person started that the assistant wrote (an unedited draft, a staff visit message): it waits until the question is answered and then a person approves it.
- `GET /conversations/{lead_id}/not-a-customer` (Owner): for the confirm text -> `{can_press, refused: null | "has_business_records" | "no_number", visits: [{starts_at}], other_contacts}`.
- `POST /conversations/{lead_id}/not-a-customer {request_id}` (Owner only): in one step every contact with this number is removed (contact, text, phone messages, notes of earlier calls), upcoming visits are cancelled, and the number is ignored from now on (no message from or to it is stored; a STOP is still recorded; incoming calls are still answered; we never call it). Answer `{ignored, removed, contacts_removed, visits_cancelled: [{starts_at}], can_send_after_undo}`; the same request id again answers the same. 409 `has_business_records` / `no_number_to_ignore` / `erasure_key_missing` (the number or e-mail of a contact with this number could not be put on the do-not-contact list; there is no "without a key" choice here, the person can only try again later): nothing happened.
- `GET /ignored-numbers` (Owner): `{ignored_numbers: [{id, last3, created_at}]}`. `DELETE /ignored-numbers/{id}` (Owner): undo -> `{can_send}` (false when the number was stopped before the press or after it). Old text stays gone; a new message makes a new contact.
- These routes are screen only: the AI assistant never calls them.
- Confirm text: their messages and text are removed for good, with the notes of earlier calls; the visits listed are cancelled; incoming calls are still answered but we never call them; after an undo a new message makes a new contact.
