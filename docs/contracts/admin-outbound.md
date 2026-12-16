# Contract: staff controls for real outbound calls (C1 -> C2, 16 Dec 2026; migration 998310)

Staff (owner, support, finance read; owner changes). Every change is one staff-log row. No customer data in any answer.

## `GET /v1/admin/telephony/outbound`  (owner, support, finance)
    {
      "mode": "off" | "sandbox" | "live" | null,       // the API's own TELEPHONY_MODE
      "live_confirmed": true | false | null,           // TELEPHONY_LIVE_CONFIRMED
      "outbound_real": true | false | null,            // OUTBOUND_REAL: the deployment kill switch (a settings release, not a button)
      "outbound_enabled": true | false | null,         // TELEPHONY_OUTBOUND
      "paused": false,                                 // the staff pause: no NEW real outbound call is started while it is true (calls already ringing or talking finish); shows true when it cannot be read (fail closed)
      "paused_reason": null | "text", "paused_at": null | "<iso>",
      "daily_cap_default": 20 | null,                  // outbound calls per workspace per day (launch week); null = no platform cap
      "calls_today": {"placed": 0, "refused": 0, "answered": 0},    // India day, real outbound only (not simulated)
      "refusals_by_reason": {"no_proof_of_request": 2},             // gate closed words, today
      "abandoned_rate_24h": 1.5 | null,                // percent; null while there are too few answered calls
      "complaints_paused_workspaces": 0,               // paused by complaints (2 stops in 10 days, or 5 logged)
      "workspaces_with_outbound_on": 0                 // own verified number and the accepted usage statement
    }
Show "Real outbound is ON" only when `mode == "live"` and `live_confirmed` and `outbound_real` and not `paused`; otherwise say why not (a sentence per switch).

## `POST /v1/admin/telephony/outbound/pause`  (owner staff only)
Body `{paused: true|false, reason: "3 to 300 chars"}` -> `{paused}`. While paused, every REAL outbound call is refused with the closed word `outbound_paused_by_staff` (call row, Calls list: "Not called: Stack19 has paused outgoing calls for now"). Test calls to the owner's own phone in sandbox mode are not affected. Errors: 422 `validation_error` (reason too short, bad type), 403 not the owner, 401.

## `PUT /v1/admin/telephony/outbound/limits`  (owner staff only)
Body `{daily_cap_default: 1..10000 | null, reason}` -> `{daily_cap_default}`. The most outbound calls ONE workspace may place per India day (refused calls are not counted); at the limit the gate refuses with the closed word `daily_cap` ("Not called: this workspace has reached its limit of calls for today"). `null` removes the platform cap. Default 20 at launch week.

## What the calls screens must know
New closed word `outbound_paused_by_staff` (the web's `REFUSED_REASONS` in `lib/calls/test-call.ts` and `lib/calls/view.ts` need it, with its sentence `tc.no.outbound_paused_by_staff`); `daily_cap` already existed and now really fires (the API had never given the gate a cap).
