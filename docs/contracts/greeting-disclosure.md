# Contract: the AI mention in a call's opening line (C1 -> C2), 30 Nov 2026

Replaces the 21 Nov contract (it said the switch was OFF by default: that is no longer true). Owner decision of 30 Nov 2026.

## The rule
1. **ON by default** for every business and employee. The migration turns every stored "off" without the current promise back to ON (including the old first switch).
2. **OFF only while a current written promise stands**, accepted by the **Owner** (with the authenticator's code where the Owner turned it on). Admins and the assistant's plan cards cannot. The database enforces it: a save with "off" and no current promise is refused, and a caller cannot write the promise itself. Turning it back ON needs nothing. "Reset to defaults" removes the promise (ON again).
3. **Never a setting:** a person who asks whether this is a person, a robot, a recording or an AI (any of the call languages, also indirect or pushy: "swear you are a person") is told it is an AI assistant, by code, and it never claims to be a person. No employee, training or owner text changes this.
4. The outbound check `no_ai_disclosure` lets an opening without the mention through only with the current promise. A setting that cannot be read counts as ON. Each call's row stores `ai_disclosed` truthfully (false = this call's opening did not mention it). Recording and monitoring notices, consent, do-not-call, 10:00-21:00 and the 7-day rule are unchanged.

**Opening line only.** The WhatsApp line "This message is from the business's AI assistant." is NOT affected: it stays on whatever this setting says (campaign previews show it too).

## The written promise
`GET /v1/tenants/{t}/talk-training/ai-undertaking` (Owner, Admin)

    {version: "ai-mention-off-2026-11-30", title, lead, points: [4 strings], accepted: boolean, accepted_at: string | null}

**Show exactly what this returns** (the owner approved the wording; do not copy it into the web). Today:
* title: "Turn off the AI mention in the opening line?"
* lead: "I understand and agree:"
* 1. "My assistant will no longer say it's an AI in its opening line." 2. "It will still say it's an AI whenever a caller asks, and will never claim to be a person." 3. "My business is the caller. I'm responsible for following the law, including telling callers anything the law requires, and for complaints or penalties that result from my calls." 4. "I won't use this to make anyone believe they're talking to a person."

`POST .../talk-training/ai-undertaking` (Owner; second factor where on) body `{accepted: true, version}` -> 201, the training. **`version` is the one you showed.** `409 ai_promise_stale` when the wording changed since (read it again). Accepting changes no setting. `422` without both fields, `403` for others.

## The setting
`GET/PUT /v1/tenants/{t}/how-assistant-speaks` (PUT: Owner)

    say_ai_when_greeting: {value: boolean, saved: boolean, undertaking_accepted_at: string | null}   # value true unless a current promise stands AND the owner chose off
    PUT {"say_ai_when_greeting": false, "say_ai_undertaking": {"accepted": true, "version": "<shown version>"}}   # accept and switch off in one step
    PUT {"say_ai_when_greeting": true}     # or null: back on, nothing needed

Errors: `409 ai_undertaking_required` (off without a current promise: open the promise), `409 ai_promise_stale`, `422 invalid_value`, `403`.

**Per job** (unchanged shape): `settings.more` `{key: "say_ai_when_greeting", type: "choice", value: "business" | "on" | "off"}`; "off" needs the same current promise (`409 ai_undertaking_required`).

## Screen (suggestion)
One switch, on by default: "Say it's an AI assistant in the opening line". Turning it off opens the promise (title, lead, four numbered points, a tick "I accept", Cancel / Turn off). Under the switch, always: "If a caller asks, it always says it's an AI." If `undertaking_accepted_at` is set, show the date. Hide or disable the switch for non-Owners.
