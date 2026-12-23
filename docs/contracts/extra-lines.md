# Extra lines: more "calls at once" for a workspace (26 Nov 2026)

Switch: API `EXTRA_LINES` (off) and the database switch `ops.line_settings.enabled` (off; `app.operator_set_extra_lines`); web `EXTRA_LINES` (off, `mock` on staging). Migration `20261231992500_extra_lines.sql`.

## The rule
- A workspace's lines = **1 included channel** (for a shop with at least one number; all its numbers share it, as they share the VoiceLink client's channels; owner, 23 Dec 2026, migration 20261231998780) + the **extra lines** it bought that are working. "Calls at once" is that number: the gate refuses a new call beyond it (see `calls.md`, "Calls at once").
- An extra line costs **Rs 199 a month** (199 credits; `ops.line_settings.price_paise`, 19900, owner 23 Dec 2026), taken from the credits wallet when it is bought and again every month. Our cost at VoiceLink is about Rs 99 a channel. GST was already added when the credits were bought: nothing more is taken.
- At most **20 lines** in a workspace (`ops.line_settings.default_cap`); Stack19 changes one workspace's limit with `app.operator_set_line_cap(tenant, max)`. The included lines of a number (1 for a number bought from 26 Nov 2026, `phone_numbers.included_lines`; 2 for an older one) are not rows: they cannot be cancelled.
- Only the **Owner** adds or cancels (with the second factor when the Owner has turned it on). Owner and Admin read.
- A workspace that is not billed (`tenants.billing_exempt`: Customer Zero, demos) pays nothing.

## Routes (404 when `EXTRA_LINES` is off)
| | | |
|---|---|---|
| `GET /v1/tenants/{t}/extra-lines` | Owner, Admin | `{enabled, price_rupees, cap, numbers, included, total, can_add, extra: [{id, status, working, paid_until, cancel_at_period_end, grace_until}]}` |
| `POST /v1/tenants/{t}/extra-lines` | Owner | `{key}` (one per press; the same key twice is the same line) -> `201` the line, paid and working |
| `POST /v1/tenants/{t}/extra-lines/{id}/cancel` | Owner | works to the end of the paid month; `keep` takes it back |

Refusals are `409 lines_unavailable` with `reason`: `paused` (the platform switch), `at_limit`, `no_number`, `not_enough_credits` ("There are not enough credits for a line. Add credits first."), `unavailable` (the channel could not be bought: the credits were given back); `404 not_found` for a line that is not there.

## How it works
1. `extra_line_buy` (one database transaction): every rule, the wallet charge (`pricing.spend`; a `usage` row of kind `line`, shown in the statement as "Extra calls at once line"), the row. Not enough credits rolls everything back.
2. The API then asks the **channel port** to buy the channel. Providers: `FakeChannels` (staging and tests: nothing bought, nobody called) and `VoicelinkChannels`, a SKELETON behind `VOICELINK_CHANNEL_BUY` (off): it does the read-only wallet check and stops at `not_built`. In production with the fake provider the team gets a Needs-you item to buy the channel by hand.
3. `extra_line_channel_result`: bought -> the line counts; failed -> the line ends and the first month goes back to the credits.
4. The worker pass `extra_lines_renew` (every tick, idempotent): a line due is renewed (one charge per line per month); with too few credits it gets **3 days of grace** (still works, the Owner has a "Needs you" item that opens Credits), then **pauses** (does not count), and resumes by itself when credits are added; paused for 30 days it ends. A cancelled line ends at the end of the paid month. The pass also retries a paid line whose channel was not bought and gives back the channel of an ended line.

## Not built (say so)
VoiceLink's real channel purchase and give-back (no endpoint in the API text we hold); an admin-console screen for the price and a workspace's limit (the two operator functions are the way); the Plivo and Exotel inbound paths do not read the workspace's lines (VoiceLink is the provider).

## Making the line true at VoiceLink: ONE writer (23 Dec 2026, migration 20261231998780; VOICELINK_CHANNEL_BUY, EXTRA_LINES off; planner's design after the second review of #1736)
- A shop's channels are its VoiceLink business client's `channel_count`; every number mapped to that client shares them (two channels: two calls at once, on either number; tested 23 Dec on the practice number).
- **The API never writes to VoiceLink.** Buying: it checks first, read only (a verified client; not held; the client holds the shop's numbers and only them; our wallet floor; a free channel in our pool). A clear "not possible" charges nothing: `409 lines_unavailable`, reason `unavailable`, "Not possible right now. You were not charged. Please try again later." No team message for ordinary refusals. Then the wallet is charged and the line starts `checking` (`working` false; the screen says "Being added. This usually takes a minute or two."). It counts for calls only once VoiceLink shows it.
- **Only the worker writes**, one pass at a time (`ops.extra_channel_slots` 'pass', renewed before each write). Per client the database keeps `channel_base` (the count before our first change, saved BEFORE the first write). Wanted = base + the shop's lines that are checking or working (active, grace). Each pass reads the client, records it (`extra_channel_observe`), and writes `Update Client` (the client's own profile and the new count) only when the count differs from wanted, up or down; when lowering never below the shop's calls going on. A lost answer, a crash after a write, a late change, a failed put-back and two purchases all come right in a later pass.
- **Settling** (in the database, from each read): a checking line becomes working when a read shows wanted reached (oldest first; its month starts at that moment). 15 minutes without that: its first month goes back whole, once, and it no longer counts; the next passes bring the client back down. Not enough free channels, or a clear refusal of the raise: the NEWEST checking lines are refunded at once, the rest kept. A cancel while checking: ended and refunded at once.
- **Holds**: a count that is neither the last seen, the last tried nor wanted is a change by hand: nothing is written to that client and the team is told; only `app.operator_extra_channel_rebase(tenant, reason)` (operator, audited, a reason of 10 to 200 plain characters, refused while a line is checking) takes the current count as the new base. A client that holds another shop's number, or none of ours, is held (`client_mismatch`), checked before the base is saved and before every write; cleared by itself once the client is right.
- **The whole row** is compared before and after a write (names, e-mail, active, threshold, numbers, phone, currency, verified status, plan; not the wallet balance, which moves with every call); the team gets the field names, never values.
- **Team messages**: `admin.alerts` kind `extra_channel`, one per client and word while unacknowledged (`client_mismatch`, `hand_change`, `vendor_refused`, `other_fields`, `too_few`, `too_many`), never shared with the recording check.
- **Daily comparison**: once a day by the 'daily' slot, every client against wanted; too few and too many reported; one bad shop never stops it.
- **Start-up**: with EXTRA_LINES on, VOICELINK_CHANNEL_BUY on and no VoiceLink login, the API and the worker refuse to start; in production EXTRA_LINES without VOICELINK_CHANNEL_BUY refuses to start (never the fake provider).
- **Before EXTRA_LINES may go on** (outside this change): TELEPHONY_MAX_CONCURRENT=2 for all shops raised (after the load test); the two hand-attached numbers on their own clients (the owner's shop keeps two channels); the production stock job's limits (at most 1 order a day, 3 channels a month, Rs 200 an order); one real run of the update call on client 5911 (no number) by the owner's typed line.
