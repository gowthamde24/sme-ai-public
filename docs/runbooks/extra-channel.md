# Extra channel: operator runbook (23 Dec 2026; EXTRA_LINES and VOICELINK_CHANNEL_BUY off)

How the extra channel works: `docs/contracts/extra-lines.md` ("ONE writer"). This page covers what staff do when the worker stops or alerts.

## Alerts (staff console, kind `extra_channel`; one per shop's client and word)
| word | meaning | what to do |
|---|---|---|
| `client_mismatch` | The shop's VoiceLink client holds another shop's number, none of ours, or can't be read in full. Nothing is written to it. | Fix the mapping in the VoiceLink portal (each shop on its own client). The hold clears by itself on the next pass once the client is right. |
| `hand_change` | The client's channel count was changed outside Stack19 (the same unexpected count on two reads in a row). Nothing is written. | Find out who changed it and why. Wait until no line of the shop is "being added". Then run the rebase below. |
| `pool_empty` | A shop pays for working lines its client doesn't hold, and our pool has no free channel. | Buy channels for the pool now (the stock job's limits apply), or raise the client by hand and rebase. |
| `vendor_refused` | VoiceLink refused a channel change (not a lack of channels). Lines being added were refunded. | Check the client in the portal (e-mail, active state). |
| `other_fields` | Fields other than the count changed with a write (names only in the alert). | Compare the client in the portal; correct it by hand if needed. |
| `too_few` / `too_many` | The daily check found the client holding fewer or more than the database expects; or, in any pass, a shop's client has held fewer than its paid lines need, or more than wanted (a lowering that doesn't work), for over an hour. The time calls hold a lowering up isn't counted. | Too few: the shop pays for channels it doesn't have. Raise the client or refund. Too many: our cost, so lower it or rebase. |

## Rebase (operator, audited)
Takes the client's current count as the new base and clears a hold. Refused when nothing is held, while a line is being added, or when the client holds fewer than the shop's own channel plus its paid lines.

```sql
select app.operator_extra_channel_rebase('<tenant uuid>', '<reason: 10 to 200 plain characters>');
```

Run it as the database owner (SQL editor). It writes an audit event `extra_line.rebased` with the reason and the old and new base.

## The worker
- One pass at a time (`ops.extra_channel_slots` 'pass'; the slot lapses by itself after 5 minutes). A pass stops after 60 seconds and the next one continues with the next shop.
- Lines that wait 15 minutes for VoiceLink are refunded at the start of every pass, even when VoiceLink can't be read.
- Way back for the whole feature: the header of `supabase/migrations/20261231998780_extra_line_channel_target.sql` (delete the `extra_channel` alerts first).
