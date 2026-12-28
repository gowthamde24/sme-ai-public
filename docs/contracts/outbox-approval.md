# Who approves a message to a customer (28 Dec 2026)

CLAUDE.md rule 3 needs an approval path for anything that goes to a customer. This is it for single WhatsApp messages in the outbox.

**The rule.** A message with a price, a promise or a complaint goes to a customer only when a named person of the shop with the role Owner, Admin or Sales wrote it or approved it. That person's name is recorded (`decided_by`, `edited_by` and the message's events).

**What a person types goes at once.** An Owner, Admin or Sales person who types a message and presses Send has approved it. The policy may still hold it for its words. If so, `POST /outbox/messages` (and the consent ask) approves it in the same request with `outbox_decide`. That function:
- checks every block again, under lock: stop, do-not-contact, erased, the global switch and the 24-hour window, plus the daily limit as 998844 allows;
- records the person.

Retries and failures:
- A retry with the same `message_id` that still waits tries the approval again, so a failed second step is never lost.
- A second approve of a row that already went answers `state` and changes nothing.
- A person who turned on a second factor and has not passed it in this sign-in gets `403 mfa_required` ("confirm with your authenticator app"). The message then waits in Approvals.

**What still waits for a person.**
- The assistant's drafts that nobody approved. A press on the draft's Send button, or the Owner's words in the chat, approve it.
- Sales may approve, edit and reject only single chat messages of a person or of the assistant (`source` owner or assistant, category reply_to_inbound, info, visit, followup or other). This is migration 998863.
- Payment requests and order updates (`order_status`), campaign reminders (`campaign_reminder`) and other system rows stay with the Owner or an Admin.
- A Viewer and another shop never approve, edit or reject.

**Unchanged.** Do-not-contact, the 24-hour window, quiet hours for messages nobody asked for, the daily limit, an unpaid shop and billing.

Proofs:
- `services/ai-api/tests/test_outbox_typed_sends.py`
- `services/ai-api/tests/test_outbox_routes.py` (the role matrix)
- `supabase/tests/database/511_sales_send_own_and_drafts.test.sql`
