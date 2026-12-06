# Quick start (test mode)

You need a workspace owner or admin to make a key. Test mode never reaches a real person: nothing is dialled and nothing is sent.

1. **Make a key.** In the app: Settings, Developers, New key. Give it the scopes `leads:write`, `leads:read` and `calls:read`. Copy the secret (`sk_test_...`) now: it is shown once.
2. **Check it works.**
   ```
   curl -s $BASE_URL/api/v1/me -H "Authorization: Bearer $API_KEY"
   ```
   You get the key's name, its scopes and the workspace. Every answer carries `Stack19-Mode: test`.
3. **Post a lead.** A lead needs a name, a phone or an e-mail, and the person's consent. The `Idempotency-Key` header is required (see [Idempotency](idempotency.md)).
   ```
   curl -s -X POST $BASE_URL/api/v1/leads \
     -H "Authorization: Bearer $API_KEY" -H "Idempotency-Key: first-lead-001" -H "Content-Type: application/json" \
     -d '{"name":"Ravi Kumar","phone":"+919800000001","source":"website","consent":{"given":true,"text":"I agree to be called about my enquiry."}}'
   ```
   The lead goes to the workspace's **sandbox**, never into its real leads.
4. **See the simulated call.** Inside the workspace's calling hours a simulated call is queued at once and finishes about 30 seconds later. The outcome comes from the **last digit of the phone number**: 1 interested, 2 not interested, 3 call back, 4 no answer, 5 visit booked, anything else interested.
   ```
   curl -s "$BASE_URL/api/v1/calls?lead_id=<the lead id>" -H "Authorization: Bearer $API_KEY"
   ```
5. **Get told instead of asking.** Add a webhook endpoint in Settings, Developers; see [Webhooks](webhooks.md).

Something went wrong? [Errors](errors.md) lists every code.
