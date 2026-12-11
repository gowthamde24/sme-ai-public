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
  "page_url": "https://stack19.com/early-access",
  "user_agent": "<the VISITOR's browser, not the web server's>",
  "fbc": "fb.1.<ms>.<fbclid>",
  "fbp": "fb.1.<ms>.<number>"
}
```

`event_id` is 8 to 64 of `A-Z a-z 0-9 . _ : -`. `fbc` and `fbp` may be left out. Nothing inside this field can refuse a sign-up: a missing or malformed value means no event (or, for `fbc` and `fbp`, an event without it).

- The event is sent after a **new** entry is saved and after the answer has gone out: one try, 3 seconds at most, errors ignored. A repeat sign-up sends nothing.
- Sent to Meta: `Lead`, the time, `event_id`, the page address without its query, the user agent, `fbc` and `fbp` if given, and SHA-256 hashes of the e-mail (lower case) and the phone (digits with country code). Not sent: name, town, kind of business, language, IP address.
- Logged: whether it was sent and the HTTP status. Nothing about the person.

## Rules for the web (browser half)

1. Show the tick only when the notice says `ad_measurement: "meta"`. Unticked at first, not required, and separate from the marketing tick.
2. Without the tick: do not load the pixel and do not send the field.
3. With the tick: make one `event_id` (`crypto.randomUUID()`), send it in the field, and when the sign-up succeeds call `fbq('track', 'Lead', {}, {eventID})`. The same id is how Meta counts the two as one.
4. Take `user_agent` from the visitor's own request headers, `fbc` and `fbp` from the `_fbc` and `_fbp` cookies. If there is no `_fbc` cookie but the visitor arrived with `fbclid`, build `fb.1.<time of arrival in ms>.<fbclid>`.
5. Give the pixel no form data: no manual or automatic advanced matching, and `fbq('set', 'autoConfig', false, PIXEL_ID)` so that it does not read the page's buttons and fields.
6. The public pages' content security policy must allow `connect.facebook.net` (script) and `www.facebook.com` (beacon). The app pages must not.

## Release order

Neither side has to go first. The web sends the field only when the running API says so; an older web never sends it. The privacy notice must be updated **before** the switch is turned on.

## Draft words (not live, need the owner's approval)

**Privacy notice paragraph.**

> **Measuring our adverts.** If you join our early-access list and tick the box for advert measurement, we tell Meta (Facebook and Instagram) that a sign-up happened, so that we can see which adverts work. We send your e-mail address and phone number only in a scrambled (hashed) form, which Meta can match to its own accounts, together with the address of the page, your browser's description and Meta's own identifiers for the advert you came from. We do not send your name, town or kind of business. With the box ticked, your browser also runs Meta's measurement script, which stores a cookie. Meta handles this under its own data policy. You do not need to tick the box to join. You can withdraw by writing to our privacy address; we cannot take back what was already sent.

**Tick box.**

> Tell Meta that I signed up, to measure Stack19's adverts. My e-mail and phone are sent only in scrambled form. (Optional)

Telugu, Hindi and the other languages are written with the browser half.

## Not covered

- The tick is **not stored** in our database. If a stored proof of consent is wanted, it is one new column and a small change to `waitlist_join`.
- `utm_*` values are not stored or sent.
- The processors list (`app/dpdp/data/subprocessors.json`) describes Meta for WhatsApp, lead ads and sign-in only; it needs this purpose added in the same release as the notice.
- Not run against Meta. The first test uses the test event code.
