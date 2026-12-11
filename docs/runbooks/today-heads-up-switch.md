# Today heads-up for an Owner without two-step sign-in (platform switch `today_two_step_heads_up`)

Migration 20261231997951. The item `two_step_off` ("Protect your account: turn on two-step sign-in") in Today's Needs you. Two-step sign-in stays optional for everyone: this is a nudge, never a block.

**The switch is OFF by default** (`public.platform_flags`, key `today_two_step_heads_up`). With it off the database sends nothing and Today is exactly as before.

## Before switching on (all three)
1. **The web offers "Not now"** next to the item: `POST /v1/tenants/{t}/today/heads-up/two_step_off/dismiss` (Owner; hides it for 30 days for that person; it may come back after that). **Do not switch on until the dismissal exists in the web.**
2. **Exempt every account that has chosen not to use two-step sign-in** (the owner decides which; an exempt account is never nagged, and no button changes it):
   `select app.operator_exempt_heads_up('<the account's e-mail>', 'two_step_off');`  returns 1 (done) or 0 (no such account, nothing changed). The e-mail goes in the operator's command only: never in a file, a pull request, a log or a message to an outside service. SQL goes to the planner first and needs the owner's typed words.
3. The web release that knows the kind `two_step_off` and the target type `security` (opens Settings > Security) is live (docs/contracts/today-summary.md).

## Switch
`select app.operator_set_today_two_step_heads_up(true);` on; `(false)` off again (the item disappears at once; dismissals and exemptions are kept).

## Checks
* `select key, enabled from public.platform_flags where key = 'today_two_step_heads_up';`
* How many people are exempt or have said "Not now" (counts only): `select kind, count(*) filter (where until = 'infinity') as exempt, count(*) filter (where until <> 'infinity' and until > now()) as not_now from public.person_heads_up group by kind;`
