# WhatsApp customers whose number Meta does not show

Migration `20261231998620_wa_inbound_without_number.sql`. Tests: `services/ai-api/tests/test_wa_without_number.py`, pgTAP `437_wa_inbound_without_number`.

## Meta
Since April 2026 a customer who uses a WhatsApp username may arrive without a number ("Business-scoped user IDs", https://developers.facebook.com/documentation/business-messaging/whatsapp/business-scoped-user-ids, read 22 Dec 2026):
- `messages[].from` (the number) can be left out. `messages[].from_user_id` (the business-scoped user id, e.g. `US.13491208655302741918`) is always there.
- `contacts[].wa_id` can be left out. `contacts[].user_id` (the same id) and `contacts[].profile.username` are there.
- Meta includes the number anyway if the business wrote to or heard from that number in the last 30 days, or has it in its contact book.

## What happens
- **The webhook** reads `from_user_id` only when there is no `from`. It must match `^[A-Z]{2}\.(ENT\.)?[A-Za-z0-9]{1,128}$`, or the message is dropped as before. The profile name is matched by `contacts[].user_id`. The username is never read.
- **The API** sends `public.wa_ingest_inbound_user` a keyed hash of the id: `HMAC(API key, "wa_user:" + id)`, the same key ring as phone keys. The id itself never reaches the database.
- **The database:**
  - The person is a contact WITHOUT phone or e-mail, named by their profile name or "WhatsApp customer".
  - They get a lead (source `whatsapp`) and an enquiry with the words, which are cleaned as for any WhatsApp message.
  - The hash sits in the contact's phone slot of `suppression.contact_keys`. The next message finds the same person through it, and only among contacts without a number.
- **No consent is recorded.** Every sending path refuses the person:
  - the outbox `no_phone` (replies, automatic and away replies, the owner's messages, campaigns, follow-ups), checked again at send time;
  - plans (`outreach_skip` gives `no_phone`) and call lists.
  - The business answers from its own phone. Sending to such a person from Stack19 is a separate decision ("option B").
- **STOP** stops the person, and the key goes on the do-not-contact list.
- **Erasure** removes the name, the words and the key row. A trigger records the `erased` marker for the key, as `app.erase_contact` does for a number. The person's next message makes a new contact that is already stopped.

## Known limits
- If the same person later writes WITH their number, that is a second contact (the number's).
- A key-version change of the API's key: the old hash no longer matches, so the next message makes a new contact.
- An Owner who types a phone number on such a contact removes the hash (the existing rule: a changed identifier forgets its key).
- Click-to-WhatsApp ad referrals and the reply-outcome reader are not run for these messages.
