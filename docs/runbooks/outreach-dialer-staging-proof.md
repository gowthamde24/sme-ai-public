# Staging proof of the automatic call-back (to run only with the owner's staging sentence; nothing here runs by itself)

Prerequisites: staging API from a main that contains this change, with `OUTREACH_DIAL_ROUTE=true`, `TELEPHONY_MODE=sandbox`, the demo workspace's own number on the VoiceLink line, `TELEPHONY_SANDBOX_NUMBERS` = the owner's own phone; staging worker with `OUTREACH_DIALER=voicelink`, `OUTREACH_API_URL=<the staging API run.app address>`. Migration 998320 applied (`public.scheduler_check`).

1. Three invented leads in the demo workspace, all with a +00 test number EXCEPT lead A, which uses the owner's own sandbox phone:
   - A: a web-form enquiry with the consent line ticked today (`lead_arrivals` row, source `website_form`), consent granted -> expect `placed` (the owner's phone rings, the opening says where the enquiry was sent).
   - B: imported by file (no digital proof) -> expect `no_proof_of_request` on the refused call row; nothing rings.
   - C: like A but marked do-not-contact -> expect `suppressed`; nothing rings.
2. Create a standing speed-to-lead rule for the workspace (Owner approves it as usual), let the worker pass run (or `python -m app.scheduler` one pass).
3. Read, read-only: `select state, refuse_reason, purpose, created_at from public.phone_calls where tenant_id = '<demo>' order by created_at desc limit 5;` and the outreach item results (`outreach_items` state). Expect A `completed` or `no_answer` (as the phone behaves), B and C `refused` with the words above, and no more than one real ring.
4. Kill switch: set `OUTBOUND_REAL=false` on the staging API (new revision) and run another pass: expect every call `failed` with reason `outbound_not_real`.
5. Roll back: `OUTREACH_DIALER` empty on the staging worker; `OUTREACH_DIAL_ROUTE` removed on the API.
