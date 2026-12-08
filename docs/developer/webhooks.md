# Webhooks

Stack19 tells your server when something happens, so you do not have to ask. An owner or admin adds an endpoint in Settings, Developers: an `https://` address on a public host (no IP address, no localhost, no private network; at most 500 characters), the events it wants, and whether to include call transcripts. The signing secret (`whsec_...`) is shown **once**; rotating it stops the old one at once. At most 5 endpoints per workspace.

## Events
`call.completed` (a call ended and was answered: outcome, summary, what was captured, duration, cost), `call.missed`, `lead.created`, `lead.updated`, `job.outcome`, and `test.ping` (sent by the Test button; never retried).

## What arrives
A `POST` with a JSON body `{"id": "evt_...", "type": "<event>", "created_at": "<time>", "data": {...}}` and these headers: `Content-Type: application/json`, `User-Agent: Stack19-Webhooks/1`, `Stack19-Signature`, `Stack19-Event-Id`, `Stack19-Event`, `Stack19-Delivery`. The body is at most 256 KB: a transcript that would not fit is left out and `data.truncated` says so.

## Check the signature (always)
`Stack19-Signature: t=<unix seconds>,v1=<hex>`. The `v1` value is HMAC-SHA256 with your endpoint's secret over the text `"<t>.<raw body>"`. Recompute it over the **raw bytes** you received (not a re-serialised copy), compare in constant time, and refuse a `t` older than 5 minutes.
```python
import hashlib, hmac, time

def valid(secret: str, header: str, raw_body: bytes) -> bool:
    parts = dict(p.split("=", 1) for p in header.split(","))
    t, got = parts.get("t", ""), parts.get("v1", "")
    if not t.isdigit() or abs(time.time() - int(t)) > 300:
        return False
    want = hmac.new(secret.encode(), t.encode() + b"." + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(want, got)
```

## Delivery and retries
A `2xx` answer within 10 seconds is delivered. Anything else is retried: after 1 minute, 5 minutes, 30 minutes, 2 hours and 6 hours; the sixth failure is final (the delivery is marked failed). Redirects are never followed. The same event `id` can arrive more than once: **de-duplicate on it**. Answer fast (`200`) and do the work afterwards.

## The delivery log
Settings, Developers shows the last 30 days of deliveries per endpoint: the event, the number of attempts, the last status code, and a closed reason (`timeout`, `refused`, `tls`, `status`). Bodies are not kept.

## Safety
Stack19 refuses addresses that point at private networks, checks the address again at every delivery, connects only to the checked address, and never reads your answer's body. Webhooks send real lead and call data to **your** address: keep the secret safe and use `https` only.

## Replay, pause and limits
- **Replay.** In Settings, Developers, an Owner or Admin can send a **failed** delivery (one marked `dead`, up to 30 days old) again from the log: it starts its retry schedule from the beginning. A test event cannot be replayed.
- **Paused endpoint.** After **ten failed deliveries in a row** Stack19 switches the endpoint off so it does not keep calling a broken address. Fix your server, switch the endpoint on again, then replay what you missed.
- **Limit.** At most **600 deliveries an hour** per workspace. Over that, a delivery is recorded as failed with the reason `blocked` and is not sent; replay it later.
- **Phone number.** By default the person's phone number is **not** in the data. Switch **Send the phone number** on for an endpoint only if your server needs it and you may hold it.
