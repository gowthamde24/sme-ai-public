# Calls filters, performance and usage by AI employee (IA step 1, 27 Nov 2026): the API contract (C1 -> C2)

Base `/v1/tenants/{tenant_id}`. Errors have the one shape `{error:{code,message,retry_after,request_id}}` (a bad `days` is `422 validation_error` with `fields: ["days"]`). Money is **paise** with a `_text` beside it (`₹5.50`). A number with nothing under it is **null**, never 0 and never made up: show "-" or a "no data yet" line.

## 1. Calls: filters and counts
`GET /calls?state=&limit=&cursor=&bucket=&status=` (Owner, Admin, Sales; the old parameters unchanged)
* `bucket`: `all` (default), `incoming`, `outgoing`, `missed` (an incoming call nobody answered), `test` (sandbox or simulated), `other` (no sales or campaign purpose: a general or incoming-general call). **They overlap**: an unanswered general incoming call is `incoming`, `missed` and `other`.
* `status`: `completed`, `transferred`, `no_answer`, `rejected`, `spam`, `live` (the same closed words each row already carries in `status`).
* Anything else is `422`. Both can be given together.

`GET /calls/counts` (same roles) -> how many calls are in each, in one answer, for the tabs and chips:
```json
{ "buckets":  { "all": 8, "incoming": 2, "outgoing": 6, "missed": 1, "test": 1, "other": 2 },
  "statuses": { "completed": 4, "transferred": 0, "no_answer": 4, "rejected": 0, "spam": 0, "live": 0 } }
```
(`Cache-Control: no-store`.) Counts cover every call of the workspace, not one page.

## 2. Performance: `GET /performance?days=7|30|90&include_test=false` (Owner, Admin, Sales)
`days` 7, 30 (default) or 90. Calls that were refused, cancelled or are still live are not attempts. **Test calls (sandbox or simulated) are left out** unless `include_test=true` (a staging demo has only test calls: pass it there).
```json
{ "days": 30, "include_test": false, "attempt_limit": 3,
  "calls": { "total": 7, "answered": 3, "qualified": 2, "callbacks": 1, "answer_rate": 0.5, "qualified_rate": 0.6667 },
  "never_reached": 1,
  "speed_to_first_call_median_s": 100,
  "avg_attempts_to_reach": 1.0,
  "funnel": { "received": 4, "dialed": 3, "answered": 2, "qualified": 1, "visit_booked": 1 },
  "by_day": [ { "day": "2026-11-27", "calls": 3, "answered": 2, "qualified": 1 } ],
  "by_hour": [ { "hour": 0, "calls": 0, "answered": 0 }, "... 24 rows ...", { "hour": 10, "calls": 2, "answered": 1 }, { "hour": 23, "calls": 0, "answered": 0 } ] }
```
* **Qualified call** = an answered call whose category is `interested`, `visit_booked` or `order_likely`; **a call that has a stored qualification result (docs/contracts/qualification.md) is qualified when the job's rule said `qualified`, instead**. No rule, no stored result, today's definition. `calls.qualification` = `{qualified, rejected, unclear}` counts the answered calls with a stored result. **`qualified_rate`** = qualified / answered calls (null with none answered). **`answer_rate`** = answered outgoing calls / outgoing calls (null with none).
* **`callbacks`** = answered calls with category `call_back_later`.
* **`never_reached`** = leads that had calls in the period, with at least `attempt_limit` (3) outgoing attempts and no answered call ever.
* **`speed_to_first_call_median_s`** = median seconds from a lead arriving (leads that arrived in the period) to our first outgoing call; null when none was dialed. **`avg_attempts_to_reach`** = outgoing attempts up to and including the first answered one, averaged over leads that were reached; null when none was.
* **Funnel** (leads that arrived in the period): `received` > `dialed` (at least one outgoing call) > `answered` > `qualified` > `visit_booked` (a call with category `visit_booked`). Each step is a count of leads, so each is at most the one before it except `visit_booked` (a booked visit need not follow a qualified call by category).
* **`by_day`**: one row per day of the period in India time (always `days` rows, zeros included), oldest first.
* **`by_hour`** (busiest hours, 9 Dec 2026; additive: a client that does not know it ignores it): always **24 rows**, `hour` 0 to 23 in India time (a call at 04:30 UTC is hour 10), oldest hour first, zeros included. `calls` = the calls of the period (the same calls as `calls.total`, so the same test-call rule) that were created in that hour of the day, summed over every day of the period; `answered` = how many of those were answered. The 24 `calls` add up to `calls.total`. The busiest hours are the rows with the largest `calls`; the best hours to reach people are the rows with the largest `answered`. No name, number or text is in it. While the database predates the field the list is empty (`[]`), never invented.

## 3. Usage by AI employee: `GET /billing/usage-by-employee?days=7|30|90` (Owner, Admin)
```json
{ "days": 30, "total_spent_paise": 600, "total_spent_text": "₹6",
  "employees": [ { "employee_id": "uuid", "name": "Priya", "role": "sales", "is_default": true, "status": "on",
                   "spent_paise": 550, "spent_text": "₹5.50", "calls": 3, "minutes": 4.0,
                   "avg_paise_per_call": 183, "avg_per_call_text": "₹1.83", "avg_call_seconds": 80, "share": 0.9167 } ],
  "searches": { "spent_paise": 50, "spent_text": "₹0.50", "searches": 1, "share": 0.0833 },
  "balance_paise": 99400, "balance_text": "₹994",
  "daily_spend_paise": 43, "runway_days": 2319, "runway_text": "about 2319 days",
  "spent_24h_paise": 300, "spent_24h_text": "₹3", "calls_30d": 3,
  "last_top_up": { "at": "2026-11-27T10:58:16Z", "amount_paise": 100000, "amount_text": "₹1,000" } }
```
* One row per AI employee of the workspace (archived ones only when they spent something), biggest spender first. A call with no employee noted counts for the default employee. `minutes` is the billed minutes (half-minute steps). `avg_*` and `share` are null when there is nothing under them (no calls, nothing spent).
* **`calls_from`** (23 Dec 2026, additive): `"charges"` = the calls and minutes are the charged ones. `"calls"` = the workspace is billing-exempt, nothing of it is ever charged, so its `calls`, `minutes`, `avg_call_seconds` and `calls_30d` are counted from its real calls (answered, ended, with a length, no test call; the same half minutes) and `avg_paise_per_call` is null. They are ANSWERED calls: 0 does not mean that nobody called (missed calls are on the Calls page), so a screen never says "no calls" from it. Without the field (an older API) or with `"charges"` a screen says nothing about a free shop's calls. Database: migration `20261231998798`; an API on an older database answers `"charges"`.
* **`searches`** (Lead Finder searches) is its own row: they have no employee.
* **Runway** (changed 22 Dec 2026, audit items 10 + 11): `daily_spend_paise` = the last **7 days'** calls and searches / 7 (the API computes it from the same function's answer for `days=7`; the monthly number rent is NOT daily spending); `runway_days` = balance / that, rounded down; **null (and `runway_text` null) when no call or search cost anything in those 7 days**: say "no spending yet", never a number. `runway_text` is "about N days" ("about 1 day" for 1). `rent` (additive): `{label: "Phone number rent", spent_paise, spent_text, share}`, the period's money that is neither a call nor a search (the number's rent or first month, an extra line, a rare adjustment), so the rows add up to the total; null when there is none.
* **Overview totals**: `spent_24h_*` (the last 24 hours), `calls_30d` (billed calls in 30 days, whatever `days` is; for a free workspace its real calls, see `calls_from`), `last_top_up` (null before the first one).

## Roles and safety
Each route is one database function that answers only what the caller's role may read; another workspace is a 404/403 like every other route. No phone number, name or message text is in any answer.
