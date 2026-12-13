# Staff console: Early access requests (9 Dec 2026)

The owner's first operations page: a **read-only** list of the people who asked for early access on the public site (`privacy.waitlist_entries`). Behind the existing switches: API `ADMIN_CONSOLE`, web `STAFF_CONSOLE` (with either off the route and the page are a plain 404). No new setting, table or column.

## Who and how
* Owner and Support staff only. Finance gets 403. A shop's own Owner or Admin is not staff (403 `not_staff`).
* The database proves, in this order: a signed-in account, an ACTIVE `admin.staff` row, the second factor (JWT `aal2`, 403 `second_factor_required`), the role, and a live session (401 `session_ended` after 30 minutes idle). The API adds nothing and trusts nothing else.
* **Every read is written to `admin.audit`**, exactly like the contact-requests list: action `list`, target kind `business`, target `early_access`, no business named, not shown to any shop. One line per page read. A refused call writes nothing.

## `GET /v1/admin/early-access-requests?limit=&cursor=`
* `limit` 1 to 50 (default 50, "50 a page"); `cursor` is the `next_cursor` of the last answer (422 `bad_cursor` when it is not one this API made). There is **no search and no filter on personal fields**: unknown query words are ignored.
* Newest first. Answer:
```
{ "items": [ { "id": uuid, "name": str, "business_type": "textiles|construction|education|other", "city": str, "language": "en|te|hi|kn|ta|ml", "created_at": iso, "hello_sent": bool } ],
  "next_cursor": str | null,
  "total": int,                 // all entries, not only this page
  "hello_pending": int,         // entries whose hello e-mail to our own inbox has not gone out yet
  "by_business_type": [ { "key": str, "count": int } ],   // most first, ties by key; over ALL entries
  "by_language": [ { "key": str, "count": int } ] }
```
* **Never a phone number, an e-mail address or the repeat key.** The database function `public.admin_early_access_requests(p_limit, p_after_at, p_after_id)` names its columns one by one and never reads those three (pgTAP 363 checks its source and its answer); the API's response model has `extra="forbid"`, so a stray field is an error, not a leak. The web page says "Contact details are in the hello inbox." The person's contact details stay where the worker sent them (the hello inbox).
* An empty list is `items: []`, `total: 0`, empty counters; the page says "No requests yet".
* Errors: `not_staff` 403, `second_factor_required` 403, `session_ended` 401, `bad_cursor` 422, `forbidden` for finance (the database refuses the role with 42501, shown as 403). No new error code.

## Not in this version
* No removal button (a removal on request stays the operator's call, `app.operator_delete_waitlist_entry`; its own later change).
* No export or copy of the list, no contact-details route (design: a later `POST .../contact-details` with a second reason, not built).
* No write route of any kind: the route answers only GET (POST, PUT, PATCH and DELETE are 405).

## Data
This is a new **read path** of existing personal data (name and town of a person who joined the waitlist). The row in `docs/data-inventory.md` says so. Retention is unchanged (12 months after they asked, purged by the daily job).

## Web
`/staff/early-access` (menu item "Early access requests", Owner and Support; Finance sees it greyed as "Not for your role"). Page words in English, Telugu, Hindi and Kannada (`?lang=en|te|hi|kn`, default English); the rest of the console stays English. Paging by the cursor ("Older"), a counter by business type and by language, and a line saying every read is written to the staff log.
