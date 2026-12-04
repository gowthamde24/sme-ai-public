# Contract: Instant leads, Activity and Queue (C1 -> C2), 1 Dec 2026. Contract first: the API is not written yet.

"Instant leads" = enquiries that arrive by themselves from a connected place, and what happens next. NOT in it: lists a person imports (file, pasted list, contact card), leads typed by hand, campaign rows, sample data, test leads.

## Sources (closed list, in this order; the tabs)
| key | tab | source tags | what can arrive today |
|---|---|---|---|
| `all` | All | everything below | |
| `meta_ads` | Meta ads | meta_lead_ads, click_to_whatsapp | nothing: the direct Facebook connection is not built |
| `instagram_dm` | Instagram DMs | instagram_dm | nothing: not built |
| `whatsapp` | WhatsApp | whatsapp | yes, when WhatsApp is connected |
| `website` | Website | website_form, webhook | yes, when switched on |
| `google_sheets` | Google Sheets | google_sheet | yes, a linked sheet |
| `portals` | IndiaMART / JustDial | indiamart, justdial, sulekha, tradeindia, 99acres, magicbricks, housing | yes, when connected |
| `other` | Other | email_forward, missed_calls, google_ads, any other | |

## Access
Owner, Admin, Sales. A Viewer: `403`. No phone number or e-mail in any answer here (open the lead for that). `Cache-Control: no-store`.

## 1. `GET /v1/tenants/{t}/instant-leads/summary`

    {
      "sources": [ {"key": "all", "state": "connected", "count_7d": 12, "count_total": 40, "last_at": "…" | null, "pending_count": 0}, … one per key, in the order above ],
      "queue": {"waiting_first_call": 3, "needs_retry": 1},
      "calling": {"mode": "off" | "test", "rule_on": true | false}
    }

`pending_count` (3 Dec 2026): leads Facebook announced (or a "Fetch recent leads" press queued) that are still being read, not yet stored. Only `meta_ads` and `all` can be above 0 (`all` = the sum); every role that may read the summary sees it (Owner, Admin, Sales). It is the same number as the Facebook card's `pending_count` (lead-sources cards). The New leads chip shows "+N on the way" when it is above 0 and nothing when it is 0; after a few seconds the lead is in the list (count_total grows, pending_count falls). A number only: no lead is named. Migration 996900.
`state`: `connected` | `needs_attention` | `not_connected` | `not_available`. `not_available` = it cannot be connected on this system today (say so plainly, no Connect button). `instagram_dm` is `not_available`. The Connect / Fix button leads to the existing Lead sources page.
`calling.mode`: `off` = speed to lead places no calls on this system (calls wait; say "Calling new leads is not switched on yet"). `test` (staging only) = results are made up by a test double and nobody is dialled; say so on the page. There is no "live" value yet. `rule_on` = the business has an approved, running speed-to-lead rule.

## 2. `GET /v1/tenants/{t}/instant-leads/activity?source=all&call=&cursor=&limit=25`
Newest first. One row per ARRIVAL: the same person enquiring again is a new row with `kind: "repeat"`.

    {
      "items": [ {
        "id": "<uuid>", "lead_id": "<uuid>", "name": "Ravi Kumar" | null, "source": "website", "source_tag": "website_form",
        "kind": "first" | "repeat", "received_at": "…", "message": "what they wrote" | null,
        "call": {"state": "not_planned" | "waiting" | "retry" | "called" | "stopped", "at": "…" | null, "result": "connected" | "no_answer" | "busy" | "voicemail" | "failed" | null, "reason": "<code>" | null}
      } ],
      "next_cursor": "<opaque>" | null
    }

* `call` is about the LEAD's speed-to-lead call (not about this one arrival). `not_planned`: no rule covered it. `waiting`: planned, never tried (`at` = when it is due). `retry`: tried, another try is planned (`at` = when). `called`: finished (`at` = first try, `result` = last result). `stopped`: will not be called; `reason` is one of `no_phone`, `no_consent`, `stopped`, `duplicate`, `erased`, `excluded`, `refused`, `wrong_number`, `already_bought`, `interested`, `attempts_used`, `no_channel`. An unknown reason: show "Not being called".
* WhatsApp rows: one per lead created by a chat (`kind: "first"`, `message: null`; the chat is on the lead).
* Filters: `source` = a key above (default `all`); `call` = one `call.state` or empty. Bad value: `422 validation_error`. `limit` 1 to 50.

## 3. `GET /v1/tenants/{t}/instant-leads/queue?source=all&cursor=&limit=25`
Calls still to be made, the earliest due first.

    {
      "items": [ {"lead_id": "…", "name": "…" | null, "source": "website", "received_at": "…", "group": "waiting_first_call" | "needs_retry", "due_at": "…", "attempts": 0, "last_result": null,
                  "held": null | "calling_off" | "outside_hours" | "no_minutes" | "rule_paused"} ],
      "next_cursor": null
    }

`held` says why a due call is not happening: show it instead of a time ("Waiting: calling is not switched on"). Empty lists are the honest normal case; no sample rows.
