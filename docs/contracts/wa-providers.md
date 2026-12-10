# Contract: WhatsApp providers behind one interface, and a provider connection's own inbound address (C1 owns the module; 9 Dec 2026)

Flags (all OFF by default): `WA_PROVIDERS` (404 while off), and one switch per provider: `WA_PROVIDER_360DIALOG`. With either off, `POST /v1/webhooks/wa/{connection_id}` and every `/wa-connections` route answer 404, exactly as if they did not exist. The existing Meta route `POST /v1/webhooks/whatsapp` and everything under `/whatsapp/*` are unchanged.

Design source: `reports/whatsapp-providers-design-9dec.md` (C1). Build order there: the adapter layer with Meta direct, then 360dialog; Interakt, Wati, Gupshup and AiSensy are later adapters behind the same interface (the older `docs/contracts/wa-provider-connectors.md` covers the templates-only Interakt and AiSensy sending connectors, which are untouched).

## 1. The interface (`app/whatsapp/channel.py`)
One adapter per connection (one workspace, one number). Nothing outside `app/whatsapp` branches on a provider name.

| Method | What it does |
|---|---|
| `identity()` | `{provider, account_ref (WABA id), number_ref (phone number id), display_number}` |
| `verify_webhook(headers, body)` | authenticate the sender, cross-check the account the body names, read it into the internal events `Inbound` and `Status` (`app/whatsapp/webhook.py`, the types `ingest.py` already takes). Refused: `WebhookRefused(reason)` with one of `bad_signature`, `bad_secret`, `bad_body`, `wrong_account`, `too_large`. |
| `parse(payload)` | the same reading without authentication |
| `send_text(to, text)`, `send_template(to, name, language, variables, opt_out)` | `SendResult` of the outbox (`ok`, message id, a closed failure code, `retry`) |
| `list_templates()` | `[{name, language, status, rejected_reason}]`, or `None` when the provider did not answer |
| `check_access()` | `Access{ok, reason, account_ref}`: "can this key reach this account", no message sent. `reason`: `credentials_rejected`, `rate_limited`, `unavailable`, `not_configured` |

Closed words only: nothing from a provider's own text, no number, message text, key or secret is returned, logged or put in an error.

### Implementations
* `MetaCloudAdapter` (`meta_channel.py`): a wrapper around the code that was already there, no change of behaviour. Webhook: `X-Hub-Signature-256` over the raw body with our app secret, or with the business's own app secret when every account the body names is listed (`WHATSAPP_APP_SECRETS`); reading: `webhook.parse`; sending: the payload builders and `GraphClient`. The route `POST /v1/webhooks/whatsapp` now calls it; the same tests pass unchanged.
* `Dialog360Adapter` (`dialog360.py`): 360dialog speaks Meta's own message format, so the Meta parser and payload builders are reused. New: the door (`https://waba-v2.360dialog.io`, header `D360-API-KEY`), the sender authentication and the account cross-check.
* The registry (`registry.py`): `build_registry(enabled, vault, http)` picks the adapter by the connection's `provider` word; a provider that is unknown or whose switch is off raises `ProviderOff` (never a fallback to another provider).

## 2. A connection's own inbound address
`POST /v1/webhooks/wa/{connection_id}` (public, no sign-in).

* **The workspace comes ONLY from the connection.** `connection_id` is a random 128-bit id made by the database (`gen_random_uuid()`); the connection's secret is 256 random bits made by the API. The channel account (the same one that hands Meta webhooks to the database) finds the connection with `wa_connection_for(id)`: only a connection whose number is switched on, whose provider's row is still its own (its token reference names the connection) is answered; anything else is `404`, the same answer for unknown, switched off or taken over.
* **Authentication of the sender (360dialog): HTTP Basic**, `Authorization: Basic base64(<connection id>:<secret>)`. We ask 360dialog to send exactly that header with every webhook of the connection (their webhook settings take custom `headers`; their page "Set Webhook URL with Basic Auth" shows this very form). The user must equal the id in the address, and SHA-256 of the password must equal the stored hash (constant-time). 360dialog documents NO webhook signature.
* **The payload's account is only cross-checked.** Every `entry[].id` must equal the connection's WABA id and every `metadata.phone_number_id` the connection's number; a change that carries messages or statuses must name its number. One foreign entry among ours refuses the whole body. The events then carry only the connection's own number, which the database knows belongs to exactly one workspace (a number belongs to one business).
* A group message (`group_id`) is dropped, not read as an enquiry.
* Answers: `200 {received, stored, optouts, statuses, duplicates, ignored}`; `401 unauthorized` (a wrong, missing or foreign secret: never says which); `403 forbidden` (the body names another account); `400 bad_request` (not an expected body); `413 payload_too_large` (3 MB); `404` (flag off, unknown id, number not on, provider off); `429 rate_limited` (1,200 a minute per address; 20 failures a minute per address; 1,200 a minute per connection, counted only AFTER the secret passed, so someone who knows an id cannot use up its allowance); `503 whatsapp_unavailable` (the channel account is not configured).
* Replay: events are idempotent on the WhatsApp message id inside the database (as for Meta).

## 3. Routes of a workspace (`/v1/tenants/{t}/wa-connections`)
* `GET ""` (Owner, Admin) -> `{configured, provider, status, waba_id, phone_number_id, display_phone, coexistence, key_available, key_last4}`; never a key, a secret, a hash or the connection id.
* `PUT /360dialog` (Owner, second factor) `{api_key, waba_id, phone_number_id, display_phone?, coexistence?}`: (1) `GET /waba_webhook` with the key: the key must belong to the account the Owner named, and the typed number id must be one that account holds (`numbers_on_this_waba`; fail closed when 360dialog does not say, so nobody can claim an id that is not theirs; [unverified] that the list holds number ids); (2) the connection is bound for THIS workspace by the server's own identity on behalf of the Owner (`wa_connection_bind_for`); a workspace whose Meta account is ACTIVE is refused (409 `wa_connection_exists`), never switched silently; a Meta account that is not live (pending, or switched off) may be replaced; (3) the key goes to the workspace secrets store under `sme-ws-<workspace>-conn-wa-360dialog`; (4) 360dialog is asked (`POST /v1/configs/webhook`) to post to the connection's address with the connection's secret. The number stays `pending` until the Owner switches it on with the existing `POST /whatsapp/account/activate`. A second PUT rotates the secret. Answer: `{provider, status, webhook_registered, key_last4, waba_id, phone_number_id, display_phone}`.
* `POST /360dialog/disconnect` (Owner, second factor): the number is switched off first, then the stored key is removed; the address answers 404 from then on. The row stays (switched off). If a Meta account is saved over it afterwards, a database trigger turns the row back into a plain Meta account (provider `meta`, no connection id, no secret hash), whatever path wrote it; the Owner can connect through the provider again as long as that Meta account is not active.
* No DELETE route.

### New error codes
`provider_rate_limited` (429), `provider_unavailable` (503), `wa_connection_exists` (409: the workspace already has a WhatsApp account connected another way); `provider_not_available` (409), `provider_not_connected` (409) and `provider_credentials_rejected` (422) are the words of `wa-provider-connectors.md`.

## 4. Where things are stored
* `integrations.whatsapp_accounts` gains `provider` (`meta` default, `360dialog`), `connection_id` (unique) and `webhook_secret_hash` (migration `20261231997940`); a CHECK keeps the three consistent, and a trigger (`app.wa_provider_reset`) resets a row whose token reference no longer names its connection. No new table; Meta rows are unchanged.
* The provider key: only the workspace secrets store, workspace-prefixed. No environment setting per customer. The connection secret: only in the provider's webhook settings and as a SHA-256.
* Three database functions (role first, `search_path = ''`, revoked from public and anon): `wa_connection_for` (the channel account only), `wa_connection_bind_for` (the server's identity for an Owner), `wa_connection_get` (Owner, Admin).

## 5. Sending through a provider connection (the outbox)
The outbox's channel adapter named `whatsapp` is a router (`provider_send.py`), built by `build_whatsapp_adapter` ONLY when `WA_PROVIDERS` is on; with it off the adapter is exactly the `WhatsAppCloudAdapter` that was always there.
* **Which sender:** the send context carries `provider` (`SendContext.provider`, default `meta`). The database's note may name it; otherwise a token reference `conn:<connection id>` means a provider connection (360dialog is the only one today) and anything else is Meta's own. Meta's own messages go to the unchanged Meta adapter and never touch the registry.
* **Before any adapter call, unchanged and where they were:** consent, opt-out and the do-not-contact list (checked by the number before the send), quiet hours, the sending kill switch, the owner's approval and the 24-hour window (the database claims the message and says `window_open` and which approved template to use). The router only chooses HOW.
* **Same rules as Meta's adapter:** the test allow-list first (`WHATSAPP_ALLOWED_RECIPIENTS`, for every provider); window open -> a text; window closed -> the approved template the database named with its values (never the message text, except an older single-variable template), none -> `template_required`; photos with a closed window -> `window_closed`.
* **Registry only:** the adapter comes from the registry by the provider word. A provider that is unknown or whose switch is off is `not_configured` (no retry); it is never replaced by another provider and never by Meta's door.
* **The key:** read by the adapter from the secret store of the message's OWN workspace (`sme-ws-<workspace>-conn-wa-360dialog`), by the workspace id the outbox claimed the message for, never from the context. A workspace without a stored key sends nothing. No key is ever an environment setting. The worker and the API are given the workspace secret store (`WORKSPACE_SECRETS`); without it a provider message is `not_configured`.
* **Failures are the outbox's closed words** (`not_configured`, `rate_limited` and `adapter_error`/`timeout` with `retry`, `rejected`, `window_closed`, `template_required`); the retry path is the outbox's own (offered again until `MAX_SEND_ATTEMPTS`). Nothing logs a number, a text, a key or an id.
* **Not carried through a provider connection yet:** photos inside the window (the message is `rejected`, never sent without its photos) and voice notes (left out, the text goes). The provider usage ledger records no `meta` line for a provider message (the shop pays its provider; a count line for connectors is a later step).
* Interface only, not wired to anything else: `list_templates`, `check_access` (used by connect) and template submission through a provider.

## 5b. What is NOT done
No screens, no template submission through 360dialog, no Interakt, Wati, Gupshup or AiSensy adapter.

## 6. Facts and what is not verified (360dialog's public documentation, read 9 Dec 2026)
Verified: the send address and key header; Meta's message format on send and in webhooks; custom webhook `headers` (their example: `Authorization`) and the Basic-auth form; `POST /v1/configs/webhook`; `GET /waba_webhook` answers `waba_id`; `GET /message_templates` with `fields`, `limit` and cursors; a webhook must answer 200 within 5 seconds; recipients are digits without a plus.
NOT verified (needs a test account): that `entry[].id` equals the `waba_id` of `GET /waba_webhook` (the cross-check refuses a mismatch); that a send answers `{messages: [{id}]}` (an answer without an id is treated as failed, never as sent); that `biz_opaque_callback_data` is accepted (so it is not sent: the duplicate guard is our own claim); the paging shape of the template list; the provider's error bodies (the guarded client keeps only the status); whether a group message can reach a one-to-one number; whether 360dialog retries on a non-200 beyond what Meta's page says; their terms on AI assistants; how an Owner finds the phone number id (typed by the Owner and cross-checked by the first webhook).
