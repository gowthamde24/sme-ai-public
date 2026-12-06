# Google Contacts import: the contract (connectors v2, 5 Dec 2026)

**One read, nothing kept.** The Owner or an Admin imports their own Google contacts into the Files import. Off unless `GOOGLE_CONTACTS_IMPORT=on` (every route answers 404); needs the same OAuth client as Google Calendar, `WORKSPACE_SECRETS`, `PUBLIC_BASE_URL` (https), the web address and `SUPPRESSION_HMAC_KEY` (the state is signed with it). Built with a fake Google; never run against the real one (PROVIDER-WAITING for the owner's OAuth client; to use it for people outside the Test users list Google must verify the app, because `contacts.readonly` is, as I expect, a sensitive scope: not stated on the pages I could read, the consent screen's scope picker shows the class).

## Permission and data
- One scope: `https://www.googleapis.com/auth/contacts.readonly`, requested **online** (`access_type=online`: no refresh token exists), PKCE (S256), `include_granted_scopes=false`. People API `people.me.connections.list`, `personFields=names,phoneNumbers,emailAddresses` only (no photos, addresses, birthdays, notes, groups), `pageSize=1000`, at most 5,000 contacts. The access token (one hour) is **revoked at Google as soon as the contacts are read**.
- Nothing is stored: no refresh token, no contact, no database row, no migration. The only thing parked is the short-lived access token, as a pending secret bound to the workspace and the person, for at most 10 minutes (the same one-time-ticket pattern as Connect with Zoho, `docs/contracts/crm-push.md`); an abandoned one is an expired token in Secret Manager until the planned sweep (release 8).

## Routes
| Route | Who | Answer |
|---|---|---|
| `POST /v1/tenants/{t}/integrations/google-contacts/start` | Owner or Admin; 6 a minute per workspace | `{authorize_url, expires_at}`: the page opens the address |
| `GET /v1/integrations/google-contacts/callback?code&state` | PUBLIC (Google sends the browser); 20 a minute per address | `303` to `<web>/app/tenants/{t}/lead-sources?google_contacts=<ready\|denied\|expired\|missing_scope\|error\|invalid>&ticket=<id>` (ticket only with `ready`; no token in the address; `Cache-Control: no-store`) |
| `POST /v1/tenants/{t}/integrations/google-contacts/pull` `{ticket}` | the SAME Owner or Admin who started | `{kind: "vcard", text, contacts_read, contacts_kept, left_out_no_number_or_email, truncated}`; `422 ticket_invalid` for a used, expired, foreign or made-up ticket; `409 google_contacts_refused`; `503 google_contacts_try_later` |

## What the page does with it (C2)
1. "Import from Google Contacts" calls `start`, opens `authorize_url`. 2. Back on the Files page with `?google_contacts=ready&ticket=...`: call `pull`. 3. Feed `{kind: "vcard", text}` to the **existing** `POST lead-imports/preview` and `POST lead-imports` (Files import), so the preview, the duplicate check (by phone, then e-mail, archived people left alone) and the consent choice work exactly as for a phone's own vCard file. The default consent choice is "keep only": the people are saved and nobody is contacted. Show `truncated: true` as "only the first 5,000 were read".
- A person with no phone number and no e-mail address is left out (`contacts_read - contacts_kept`); up to three numbers and two e-mails per person are written, the import takes the first number that looks like one.
- Result words for the page: `ready`, `denied` (the person pressed Cancel), `expired` (the link was used or timed out; press Import again), `missing_scope` (the person unticked the permission: nothing was kept), `error`, `invalid`.

## Verify with a real account
That `access_type=online` with `contacts.readonly` returns no refresh token and a one-hour access token; that `people/me/connections` needs no extra scope for "other contacts"; that `revoke` accepts an access token; the People API read quota; whether a Google Workspace account's admin can block it.
