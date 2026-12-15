# Measuring ad sign-ups: Meta's "Lead" event

Server half only. **Off by default.** Code: `services/ai-api/app/dpdp/ad_lead.py`. The browser half (the tick and the pixel) is not built.

## Switches (API)

`META_CAPI_LEAD=true`, `META_CAPI_DATASET_ID`, `META_CAPI_ACCESS_TOKEN` (secret). All three, or nothing happens. `META_CAPI_TEST_EVENT_CODE` is for a first test only.

## What the API does

- `GET /v1/privacy/notice` carries `"ad_measurement": "meta"` only while the event can be sent. Otherwise the key is absent.
- `POST /v1/public/waitlist` takes one more optional field:

```json
"ad_measurement": {
  "consent": true,
  "event_id": "7c0e2f6a-....",
  "page_url": "https://stack19.com/early-access",   // must be on META_CAPI_SITE_HOSTS (stack19.com, www.stack19.com)
  "user_agent": "<the VISITOR's browser, not the web server's>",
  "fbc": "fb.1.<ms>.<fbclid>",
  "fbp": "fb.1.<ms>.<number>"
}
```

`event_id` is 8 to 64 of `A-Z a-z 0-9 . _ : -`. `fbc` and `fbp` may be left out. Nothing inside this field can refuse a sign-up: a missing or malformed value means no event (or, for `fbc` and `fbp`, an event without it).

- The event is sent after a **new** entry is saved and after the answer has gone out: one try, 3 seconds at most, errors ignored. A repeat sign-up sends nothing.
- Sent to Meta: `Lead`, the time, `event_id`, the page address without its query, the user agent, `fbc` and `fbp` if given, and SHA-256 hashes of the e-mail (lower case) and the phone (digits with country code). Not sent: name, town, kind of business, language, IP address.
- `event_time` is the moment the entry was saved, so an event that is sent a little later still counts from the sign-up.
- Logged: whether it was sent and the HTTP status. Nothing about the person.
- **The waitlist-only deploy slice** (`deploy/production.sh`, CPU held back after the answer) may delay or lose the event, because it is sent after the visitor's answer. The full production stack keeps its CPU and is not affected. Check once with the test event code on the real deployment before relying on it.

## Rules for the web (browser half)

1. Show the tick only when the notice says `ad_measurement: "meta"`. Unticked at first, not required, and separate from the marketing tick.
2. Without the tick: do not load the pixel and do not send the field.
3. With the tick: make one `event_id` (`crypto.randomUUID()`), send it in the field, and when the sign-up succeeds call `fbq('track', 'Lead', {}, {eventID})`. The same id is how Meta counts the two as one.
4. Take `user_agent` from the visitor's own request headers, `fbc` and `fbp` from the `_fbc` and `_fbp` cookies. If there is no `_fbc` cookie but the visitor arrived with `fbclid`, build `fb.1.<time of arrival in ms>.<fbclid>`.
5. Give the pixel no form data: no manual or automatic advanced matching, and `fbq('set', 'autoConfig', false, PIXEL_ID)` so that it does not read the page's buttons and fields.
6. The public pages' content security policy must allow `connect.facebook.net` (script) and `www.facebook.com` (beacon). The app pages must not.

## Release
1. **Database first:** migration `20261231998040` (the tick's two columns and `waitlist_join`'s new argument). With the switch off an API without it is served as before; **with the switch on, the API must never run on a database without it** (a consenting visitor's sign-up would fail).
2. **Notice:** the web's `LEGAL_VERSION` `2026-12-11` and the API's `PRIVACY_VERSION` and `TERMS_VERSION` move in the same release (`docs/releases/privacy-version-2026-12-11.md`). Under an older notice version the API asks, stores and sends nothing, whatever the switch says.
3. **Switch** (later, when the token exists): `META_CAPI_LEAD=true`, `META_CAPI_DATASET_ID=1857738698678366`, `META_CAPI_ACCESS_TOKEN` from Secret Manager, and for the first test `META_CAPI_TEST_EVENT_CODE`.

Between web and API releases nothing breaks for the form: the web sends `ad_measurement` only when the running API says so.

## Stored proof
`privacy.waitlist_entries.ad_measurement_at` and `ad_notice_version`: when the person ticked and the notice they saw. Written only for a new entry whose visitor ticked while the measurement was on. Removed with the entry (12 months, or the operator removes it).

## Words (approved by the owner, 11 Dec 2026)

**Tick box** (the web's, with the browser half):

> Tell Meta that I signed up, to measure Stack19's adverts. My e-mail and phone are sent only in scrambled form. (Optional)

**Privacy notice paragraph:** in `apps/web/lib/legal/privacy-text.ts` (and te, hi, kn).

## Not covered

- `utm_*` values are not stored or sent.
- The cookie list (`apps/web/lib/legal/cookies.ts`) and panel still say there are no advertising cookies: the browser half must add Meta's cookie there when it adds the pixel.
- Not run against Meta. The first test uses the test event code.

## At sign-up (14 Dec 2026; migration 20261231998120)
`POST /v1/signup/ad-measurement` `{event_id, page_url, fbc?, fbp?}` -> `204` always (measurement never fails a sign-up). Called by the web with the person's token ONLY when they ticked the optional, unticked-by-default box "Tell Meta that I signed up". The tick is stored first as proof (`signup.ad_consents`: who, event id, notice version, when; one per person), then the "Lead" event is sent once after the answer, with the e-mail as a SHA-256 hash, the browser's user agent and Meta's click/browser ids when present. Nothing is stored or sent when the event is off (`META_CAPI_LEAD`), when the privacy notice in force is older than `2026-12-11`, when the address of `page_url` is not our own public site, or for a person who did not tick. No pixel or cookie before the tick (web).
