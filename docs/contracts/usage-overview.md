# Contract: the Usage overview (one read for the Usage page), C1, 5 Dec 2026

`GET /v1/tenants/{tenant_id}/usage/overview?days=7|30|90` (default 30). Owner and Admin only. Read only; it writes nothing and shows no key, no number of a person and no transcript.
Switch: `USAGE_OVERVIEW=on` (API; off by default: the route answers `404 not_found`). Nothing here depends on the pricing switches (`PRICING_V2`).

**Rule: a number that does not exist is `null` with a plain reason word, never a made-up `0`.** A real zero is `0`. Reason words (closed): `off` (the part is not switched on), `not_tracked` (nothing keeps this number), `unavailable` (the source did not answer just now). One part down does not close the page: the rest still comes back.

```json
{
  "ai": {"today_percent": 20, "month_percent": 55, "spent_today_rupees": 123.4, "state": "ok", "reason": null},
  "talking": {"today_minutes": 11.0, "day_limit_minutes": 60.0, "month_minutes": 60.0, "live_month_minutes": 50.0,
              "voice_notes_today_minutes": 1.0, "voice_notes_month_minutes": 10.0, "reason": "not_tracked"},
  "calls": {"last_30_days_minutes": 9.0, "reason": null},
  "team": {"days": 30, "items": [{"name": "Priya", "role": "receptionist", "calls": 4, "minutes": 9.0, "spent_rupees": 9.0}], "reason": null}
}
```

* **ai**: `today_percent` and `month_percent` of the AI allowance (the same numbers as `GET /ai-usage`); `spent_today_rupees` is today's spend in rupees (as `GET /ai-usage/today`, paise turned into rupees); `state` is `ok | warn | light | paused`. Both sources missing: all `null`, `reason: unavailable`.
* **talking** (call it "talking minutes", never "voice credits"): `today_minutes` = the workspace's shared talking-time ledger today (Live talk and typing by voice together) plus voice notes today; `day_limit_minutes` is the workspace's daily limit (`BROWSER_VOICE_DAY_SECONDS`). The month of Live talk and typing by voice is read through `browser_voice_usage_month` (migration 997000); on a database without it, `live_month_minutes` and `month_minutes` are `null` with `reason: not_tracked`. Voice notes keep their own day and month (`voice_notes_*`). `live_month_minutes` is the month of Live talk and typing alone (read from the ledger since migration 997000); `month_minutes` is that plus the voice notes' month, `null` while either half is missing, so a missing voice-notes number never hides the live-talk one. If the ledger cannot answer, `today_minutes` is `null` and `reason` is `unavailable`.
* **calls**: call minutes of the **last 30 days** (the sum over the team). A calendar-month figure and a plan allowance exist only behind the pricing switches (`GET /billing/usage`) and are not part of this read.
* **team**: by team member for `days` (7, 30 or 90): `name`, `role`, `calls`, `minutes`, `spent_rupees`. `items` is `null` with `reason: unavailable` when the source is down.
* `422 invalid_days` for any other `days`.

Not built, and said so: a per-day count of AI messages or tokens (the owner is not shown tokens), and a month of talking time (would need one additive read function; asked of the planner, not applied).
