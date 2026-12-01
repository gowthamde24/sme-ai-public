# Contract: Find customers, labels and prices (C1 -> C2), 1 Dec 2026. Contract first: the API is not written yet. Adds to lead-finder.md.

## Four labels instead of points
`ProspectOut` gets four new fields:

    "label": "strong_match" | "possible_match" | "check_first" | "not_a_match",
    "reasons":  [ {"code": "buyer_type", "buyer": "Boutique"}, {"code": "may_need", "items": ["Kanjivaram sarees"]}, {"code": "distance", "km": 4} ],     // 0 to 3, in this order
    "warnings": [ "possible_competitor" | "very_large" | "low_stock" ],
    "blocks":   [ "no_phone" | "contacted_recently" | "do_not_call" ]

| label | words (en) | rule (the API computes it) |
|---|---|---|
| `strong_match` | Good match | score at or above the owner's bar, our stock matches, no warning (a business type that sells no stock: the bar and no warning) |
| `possible_match` | Possible match | score 50 up to the bar, or at the bar without a stock match |
| `check_first` | Check first | any warning (this wins over the two above; a possible competitor is never hidden) |
| `not_a_match` | Not a match | under 50, or not a kind of buyer we look for |

* `blocks` are separate notes, not labels. `no_phone`: "No phone number". `contacted_recently`: "Contacted in the last 90 days". `do_not_call`: "On your do-not-call list": never offer any way to contact (no phone, no button).
* Hide `not_a_match` by default, with a "Show" link.
* `buyer` is the buyer type's English name from the business type's list; `items` are the owner's own stock item names; `km` is a whole number. No rating, review count or other Google text in a reason.
* Never show `fit_score` or `fit_reason` (the API will send `null` for both). Never show a status word that sounds as if the assistant will call ("Ready to call"): show the label. Drop every "first 10 calls", calling-hours and daily-call-cap line: the assistant never calls a prospect.
* `GET /prospects` takes `label=<one label>`; `GET /prospects/stats` adds `by_label: {"strong_match": n, …}`.

## Prices (what the customer sees; our Google cost is never shown)
`GET /lead-finder/availability` adds:

    "extra_search_paise": 4900 | 3900 | 2900 | null,     // the plan's price after the free ones; null = this plan sells no extra search
    "extra_search_buyable": false                          // false while payments for it are not switched on

`searches_per_month` / `searches_left_this_month` as today (Pay as you go 2, Pro 10, Business 100). When none are left: `access: "limit_reached"`; say "You have used this month's N searches. More are ₹49 each" and, while `extra_search_buyable` is false, "Buying more is not switched on yet" (no button).
`SearchOut` adds `"price_paise": 0 | <extra_search_paise>` (what THIS search costs the business). Stop showing `est_cost_paise`, `cost_paise` and `cost_is_estimate` (the API will send `0`, `0`, `false`).

## Google results
Keep showing `attribution` ("Google Maps") wherever a Google row is shown. A Google row may be put on a map only if the map is a Google map: otherwise hide the map for those rows.
