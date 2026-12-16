# Contract: staff console, telephony stock and provider expiry dates (C1 -> C2, 16 Dec 2026; migration 998280)

All under `/v1/admin`, staff only (the database refuses anyone who is not staff before VoiceLink is asked: a shop Owner gets the usual `403`/`401`). Read: owner, support, finance. Write: **owner staff only**, a reason in words, one row in the staff log each (actions `expiry_set`, `expiry_remove`). Nothing of VoiceLink is stored; its answer is kept 60 seconds.

## `GET /v1/admin/telephony/stock`
```json
{
  "free_channels": 2,                      // what the worker last SAW (the figure behind the low-channel alert); null = never seen
  "channels_seen_at": "2026-12-16T09:00:00Z",
  "wallet_inr": 812.5,                     // the provider balance the worker last RECORDED (daily balance check; today the Plivo account); null = never recorded
  "wallet_seen_at": "2026-12-16T05:30:00Z",
  "wallet_provider": "plivo",              // null when wallet_inr is null
  "low_limit_inr": 300,                    // below this the staff alert fires
  "numbers_for_sale": {"mobile": 7, "landline": 100, "at_least": true, "seen_at": "..."},  // read live from VoiceLink; null when the login is missing or VoiceLink did not answer. at_least: a count stops at 100 ("100 or more")
  "voicelink_wallet_inr": 4000.0,          // OUR VoiceLink wallet, read live; null when not read or not in rupees
  "voicelink_free_channels": 5,            // read live; null when not read
  "our_numbers": [{"display": "+91 94294 92464", "type": "Mobile", "expires_on": "2026-12-31", "days_left": 15, "expired": false, "in_use": true}],  // our numbers with VoiceLink's own dates
  "voicelink_reason": null                 // "not_set_up" (no VoiceLink login on this API) or "unreachable": why the live figures above are empty. Never an error status.
}
```
Say plainly on the screen when a figure is null ("not read yet", "VoiceLink did not answer").

## `GET /v1/admin/provider-expiries`
`{"items": [{"id": "uuid", "provider": "voicelink|exotel|plivo|other", "kind": "did|client|channel|other", "label": "+919429492464", "expires_on": "2026-12-31", "days_left": 15, "state": "ok|warn|soon|past"}]}`, soonest first. `warn` = 14 days or less (the staff alert starts), `soon` = 7 days or less, `past` = the date has gone.

## `PUT /v1/admin/provider-expiries`  (owner staff)
Body `{provider, kind, label (1 to 80, no < or >), expires_on "YYYY-MM-DD", reason (3 to 300)}` -> `200` the item as above (same `provider+kind+label` moves the date of the same row). `422` for a body that does not fit (unknown provider or kind, a label with markup, a reason shorter than 3 characters, an unknown field, a date more than a year in the past or ten years ahead). A non-owner staff member gets the console's usual refusal.
This replaces `select app.operator_provider_expiry_set('voicelink', 'did', '+919429492464', '2026-12-31')`.

## `POST /v1/admin/provider-expiries/{id}/remove`  (owner staff)
Body `{reason}` -> `200 {"removed": true}`; `404`-style not found when the id is not there (also after a first removal).

The staff Alerts list already shows "expires in N days" from 14 days before (migration 998180); setting a date here makes it appear there.
