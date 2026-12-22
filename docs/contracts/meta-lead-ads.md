# Meta Lead Ads (then Instagram DMs): what exists, what is missing, the build plan

Status, 1 Dec 2026: **pieces 0, 1, 2 (inside 6), 3, 4, 5, 6 and the cutting-off part of 7 are built on branch `c1/meta-connect`, every flag off.** Python tests ran against fakes; **the pgTAP files (226 rewritten, 06 catalog guard, 306 to 309) and migrations `20261231994300` to `994600` have not been run against a database**; nothing is deployed; **no call was made to Meta**. Sections 2 and 3 describe the code as it was before this work (read at commit `6e9798d0`); section 11 says what is there now. The plan of 30 Nov follows. Facts about Meta come from its public documentation; "unverified" means no page that was read settled it. Related: `lead-sources.md`, `lead-sources-v2.md`.

## Change, 1 Dec (supersedes any older line about the API callback): the sign-in comes back to the WEB
Facebook redirects the browser to the web route `GET <web>/integrations/meta-leads/return?code=…&state=…` (or `?error=…&state=…`). The public API callback no longer exists.
The route needs a signed-in person (not signed in: sign in, then come back with the same query). It calls, with that person's session:

    POST /v1/integrations/meta-leads/finish   {"state": "<as received>", "code": "<as received>" | null, "error": "<as received>" | null}
    200 {"tenant_id": "<uuid>" | null, "result": "connected" | "denied" | "missing_permission" | "expired" | "error"}

then redirects to `/app/tenants/{tenant_id}/lead-sources?meta={result}`, or `/app?meta={result}` when `tenant_id` is null. Only the person who started the sign-in can finish it (anybody else: `tenant_id: null`, `error`, and the sign-in stays unused).
Never log or keep `code` or `state`; send `Cache-Control: no-store` and `Referrer-Policy: no-referrer` on the return route. The address to paste into the Meta app as the redirect URI is `<web>/integrations/meta-leads/return`.

## Change, 1 Dec (later): one workspace at a time, and who deletes tokens
* **`META_CONNECT_TENANTS`** (API and worker; empty = nobody, or ids, or `all`) says which workspaces have Connect with Facebook (and later Instagram). Everywhere else every route is 404 and the screens answer exactly as with the feature off; the older per-address webhook stays alive until the value is `all`.
* **Web:** draw the new Facebook and Instagram cards only when `GET /v1/tenants/{t}/meta-connect` (any member) answers 200 `{facebook, instagram}`; on 404 render exactly as with `META_CONNECT_SCREENS` unset.
* **Deleting tokens:** the worker may read the secret store and not delete from it. On its tick it calls `POST /v1/integrations/meta-leads/sweep` with its own sign-in; the API deletes what the database lists and answers `{done}`. The database gives that list only to the registered worker account (anyone else: 403, nothing touched; no sign-in: 401; 10 a minute per caller). No IAM grant for the worker beyond reading.

## Change, 1 Dec (evening): granted Pages that Facebook's list leaves out; whose sign-in it is; off the list
* **Why.** The first real sign-in on staging (one Page ticked, every permission shown) answered `pages=0`: `/me/accounts` listed nothing. Meta's references do not say why. Other developers report this for Pages held in a business portfolio unless the app also has `business_management`; that is **not** proven here, and no permission was added.
* **Fallback.** Every Page that `debug_token` of THIS sign-in token names (`granular_scopes` of `pages_show_list`, minus any Page another Page permission's targets leave out) and `/me/accounts` does not list is read by id. Only after the token is our app's, valid, the same person's as kept with it, and still holds every permission. No targets means no Page. No business-wide listing, no other token, no id from a browser. At most 25. Anything that goes wrong is an error, never part of a list.
* **Advertiser proof.** A Page read by id carries no tasks, so it may be chosen only when Meta lets its token read the Page's lead forms (`GET /{page}/leadgen_forms`). Otherwise `meta_page_no_advertise`.
* **A1.** Only the member who signed in sees that sign-in's Pages and chooses one; another Owner or Admin gets `meta_signin_expired` (or the Page already held). The member and the person's hash are kept beside the token in the secret store. **Still open before a release: the database's claim step should compare `signin_by` too** (a migration).
* **A2.** A workspace taken off `META_CONNECT_TENANTS` has no lead fetched (waiting ids expire after 7 days) and no health check; a workspace that holds a Page or a sign-in can still disconnect (the web shows no button then).
* A sign-in kept by the version before this one is nobody's: press Continue with Facebook again.

## Change, 1 Dec (night): fetch recent leads (for when Meta has not sent them)
* `POST /v1/tenants/{t}/lead-sources/meta/fetch-recent` (Owner or Admin; second factor as for connect; no body) -> `{forms, found, added, already}`. 404 off or not on the list; 409 `not_connected` | `meta_permission_missing`; 429 `meta_try_later` (three presses in ten minutes per workspace); 502 `meta_unavailable`; 503 `meta_secret_unavailable` | `meta_receiving_unavailable`.
* Only the connected Page's forms (at most 25), only leads made since the connection, at most the 50 newest a press. Only ids and creation times are asked for here; each lead then goes through the SAME inbox as a webhook lead (consent from the form's tick box, duplicates, rate caps, real-data gate).
* **A fetched lead never starts an automatic call or message,** however new: the database stores it as it stores a late webhook lead (every standing rule is told it is dealt with, and the arrival carries the time Meta made it). A person may still act on it, under the usual checks. A lead the webhook announced first is an ordinary webhook lead.
* **Needs migration `20261231995100`** (its pgTAP is 313). Without it the database has no such function: the button answers `meta_receiving_unavailable` and nothing is stored.
* Web (C2): one button on the connected Facebook card, "Fetch recent leads"; then say "<found> found, <added> new" and "These are shown to you; nothing is sent or called by itself."

## 1. Decisions this builds on
* A **separate Meta developer app** is used for this work, so an app already submitted for review is not changed.
* **Phone consent (fixed rule):** a lead's agreement to be phoned is recorded only when the wording the person ticked mentions a phone call (migration `20261231993400`). Without it the lead is shown and not called. Calling hours, caps, quiet hours, do-not-call and the real-data gate stay as they are.
* Everything new is **off by default**, and off in production until the owner says otherwise.

## 2. What exists
| Piece | Where | State |
|---|---|---|
| Signature check, `leadgen` ids, lead read, field mapping, test-lead marking | `app/lead_sources/meta.py` | Never run against Meta. Graph version pinned `v21.0`. |
| Form wording (`legal_content.custom_disclaimer`) and the tick (`custom_disclaimer_responses`) | same file | Wording is title + body + every checkbox label, cut at 800 characters, kept in memory for an hour. `ticked` means every returned box is ticked. Only the first checkbox key is kept. |
| Webhook `GET`/`POST /v1/lead-intake/meta/{token}` | `routes.py`, `service.py` (`meta_verify`, `meta_receive`) | One secret address per lead source; the same value is the verify token. One app secret and **one Page token for the whole installation**. Off unless `META_LEAD_PROVIDER` is `fake` (development only) or `graph`. |
| Consent evidence and ledger | migrations `20261231940000`, `950000`, `993400`; table `lead_consent_evidence`; `app.meta_consent_apply` | The evidence is stored in the same transaction as the lead. See section 3. |
| Lead source kind `meta_lead_ads`, the `meta` card, cost per lead, speed-to-lead rules, repeat-enquiry handling, duplicate protection by Meta's lead id | `cards.py`, intake functions | `meta` has no Test and no Disconnect (`TESTABLE`, `DISCONNECTABLE`). |
| Consent tick when the owner connects a source (`JOBS`) | `consent_tick.py` | The owner's own statement. It is **not** the lead's consent and never grants phone consent by itself. |
| Web card: "Continue with Facebook", Page picker, `?meta=connected` return | `apps/web/lib/api/source-cards.ts`, `SourceCards.tsx` | It calls `POST .../lead-sources/meta/connect`, `GET .../meta/pages`, `POST .../meta/pages/{id}/select`, `POST .../meta/disconnect`. **None of these routes exists in the API.** |
| Older Lead sources screen | `LeadSources.tsx` | Shows the callback address and verify token for someone to paste into Meta by hand. |
| Operator script for the two secrets (staging) | `scripts/staging_meta_secrets.py` | For the single-token path. |
| Patterns to reuse | `app/whatsapp/graph.py` (code exchange, `debug_token`, subscribe and unsubscribe), `app/connector_vault.py` (per-business secrets), `app/google_calendar/state.py` (signed one-time OAuth state) | In use by other features. |

Staging's declared settings have `META_LEAD_PROVIDER=graph`. By the code, the card there therefore offers "Continue with Facebook", and pressing it reaches a route that does not exist. Not checked on the running system.

## 3. Gaps found in what existed before (from reading the code)
State on `c1/meta-connect`: C1, C2, C4, C5 repaired; C6 repaired for evidence (every key and the ticked words are kept; the rule that EVERY returned box must be ticked is unchanged, because changing it would grant more); C3 accepted as decided (the verdict is shown later, piece 10); D1 to D5 repaired in the new app-level webhook (the older per-source path is unchanged while Connect is off and switched off while it is on); **D6 is open**.

### Consent
| # | Gap | Effect |
|---|---|---|
| C1 | The phone-words check reads the **whole disclaimer**, not the label of the box the person ticked. | A body such as "For help, call our shop" with a box "I accept the terms" records phone consent. This does not meet the fixed rule. |
| C2 | `public.scheduler_lead_meta_consent` (migration `940000`) keeps its own copy of the grant loop. Migration `993400` patched only `app.meta_consent_apply` and `app.web_consent_apply`. | The old function still grants phone consent **without** the check. No API code calls it (`repository.meta_consent` has no caller), but the worker account may execute it. |
| C3 | The check is a word match. | "We will never call you" also matches. |
| C4 | `meta_consent_apply` skips a channel only when it is already `granted`. The import path (`app.lead_consent_grant`) changes only `unknown`. | A new Meta tick turns a `withdrawn` phone or WhatsApp consent back to `granted`, unless the contact is suppressed or erased. `app.web_consent_apply` has the same skip line. |
| C5 | If the form's wording cannot be read, a tick still records WhatsApp consent with no wording. | The website path grants nothing without wording (migration `984500`). Phone is safe: no words, no grant. |
| C6 | One unticked box of any kind (for example an optional offers box) means nothing is granted; with several boxes only the first key is stored; the 800-character cut can remove the checkbox label, which comes last. | Evidence may not show the sentence that was ticked. |

### Delivery
| # | Gap | Effect |
|---|---|---|
| D1 | A failed lead read is logged and the webhook still answers 200. | Meta retries only unanswered deliveries (up to 36 hours), so the lead is **lost**. There is no backfill. |
| D2 | Only the first 20 lead ids of a delivery are processed. | Meta may batch up to 1,000 updates; the rest are dropped with a 200. |
| D3 | The async route calls the blocking Graph and database work directly. | A slow Meta response stalls the API's event loop. |
| D4 | Meta sends one app's Page webhooks to **one** callback address; the code expects an address per business, and does not compare the payload's Page id with the source. | It cannot serve two businesses: all Pages' leads would arrive under one business. |
| D5 | The webhook shares the `lead_intake` public rate rule with every website form. | An app-wide webhook needs its own rule. |
| D6 | Test placeholders are removed before the contact check. | A test lead with only placeholder values is dropped as `no_contact` and nothing appears. |

## 4. Missing for a real connection
**In Meta (owner, in the development app):** business portfolio and app; Facebook Login for Business with a configuration (token type, Pages, permissions); our redirect address; Webhooks > Page > our callback and verify token, field `leadgen`; privacy policy, data-deletion and deauthorize addresses; roles for the testers; a Page on which the tester may advertise, with one lead form that has a custom disclaimer checkbox.

**Permissions** (Meta's lead retrieval guide): `leads_retrieval`, `pages_show_list`, `pages_read_engagement`, `pages_manage_ads`, `ads_management`, and `pages_manage_metadata` for webhooks. The token must come from a person who may advertise on the Page and the ad account. Check `ads_read` and `business_management` in the app dashboard (unverified).

**Subscription:** with the Page token, `POST /{page-id}/subscribed_apps?subscribed_fields=leadgen`. The webhook carries only ids; the lead is read with `GET /{leadgen-id}`, and the tick needs `fields=custom_disclaimer_responses` (it is not in `field_data`). Missed leads can be listed with `GET /{form-id}/leads`, filtered on `time_created`. How long Meta keeps leads: unverified.

**Review:** serving businesses that have no role on the app needs App Review (Advanced Access) and, as far as we know, business verification. This is separate from any review already running. Waiting time and cost: unverified. Whether real `leadgen` events and the Lead Ads Testing Tool work while the app is in development mode is **unverified** (Meta's pages disagree); step 11 finds out.

**In our code:** Connect routes and callback; a Page token per business in the secret store; one app-level webhook routed by Page id; `appsecret_proof`; a newer Graph version (check the changelog first); disconnect; deauthorize and data-deletion callbacks; "reconnect" when a token stops working; retry and backfill.

## 5. Flags and settings (names only)
`META_LEADS_CONNECT` and the four `META_LEADS_*` settings now exist (see section 11 and the hosting runbook). `META_LEADS_BACKFILL`, `META_CONNECT_SCREENS` and `INSTAGRAM_DMS` do not.

| Name | Where | Meaning | Default |
|---|---|---|---|
| `META_LEAD_PROVIDER` | API (and worker from step 2) | exists: `off` \| `fake` (development only) \| `graph`. Stays the master switch. | `off` |
| `META_APP_SECRET`, `META_PAGE_TOKEN` | API | exist: the single-Page path. Removed after step 6. | unset |
| `META_LEADS_CONNECT` | API, worker | new: Connect routes, per-business tokens, app-level webhook. Off: the routes answer 404 and the card says "coming soon". | `off` |
| `META_LEADS_APP_ID`, `META_LEADS_APP_SECRET`, `META_LEADS_CONFIG_ID`, `META_LEADS_VERIFY_TOKEN` | API (worker where it reads leads) | new: the separate app. Never shared with the WhatsApp app's settings. Secrets in the secret store only. | unset |
| `META_LEADS_BACKFILL` | worker | new: periodic catch-up from each connected Page's forms | `off` |
| `META_CONNECT_SCREENS` | web | new: `0` \| `mock` \| `1`, the Facebook card's Connect screens | `0` |
| `INSTAGRAM_DMS` | API, worker | section 8, later | `off` |

Also needed and already existing: `WORKSPACE_SECRETS`, `WORKSPACE_SECRETS_PROJECT`, `PUBLIC_BASE_URL`, `PUBLIC_WEB_BASE_URL`, `SCHEDULER_EMAIL`, `SCHEDULER_PASSWORD`, `LEADS_SCREENS`, `SOURCE_CARDS_SCREENS`. The worker needs its settings in the deploy script and read access to the per-business secrets.

## 6. Screens the web needs
Owner and Admin only. The paths and answer shapes the web already uses are kept: `{authorize_url}`; `{items: [{id, name, selected}]}`.
1. **Not available:** "coming soon", no button (`META_LEADS_CONNECT` off).
2. **Not connected:** what will happen, the existing consent tick, "Continue with Facebook", and the checkbox wording we recommend for the shop's form, naming a phone call and WhatsApp.
3. **Return from Facebook:** `?meta=connected|denied|missing_permission|expired|error`. Today only `connected` is read.
4. **Pick a Page:** list, one Page per business in the first version; plain messages for "no Page", "you cannot advertise on this Page" and "this Page is connected to another business".
5. **Connected:** Page name, last lead, leads this week, cost per lead, Disconnect ("leads already received stay"), and for each form read so far: "People who tick this can be phoned" or "These leads are shown, not called", with the wording.
6. **Needs attention:** connect again; subscription lost; permission removed; leads waiting to be fetched.
7. **Lead page:** one consent line: may be phoned, or not called because the ticked words did not mention a call, with the stored words.
8. Hide the copy-the-callback-address boxes of the older screen once Connect is on.

## 7. Test plan
**Automated, fake Graph, no network:** signature accepted and refused; verify handshake; routing by Page id (unknown Page, disconnected Page, two businesses in one delivery, no cross-business write); 1,000 ids in one delivery all kept; the same id twice stored once; a lead read that fails is retried and eventually shown as failed; state signed, single use, expiring, bound to the person and business; each missing permission; no token or lead answer in any log, error, audit row or response; the flag-off matrix (404, "coming soon", worker does nothing).

**Database (pgTAP):** row security and roles on the new tables; one active business per Page; consent: words in the body only, in an unticked box only, in the ticked box; ticked plus optional unticked; no wording; withdrawn stays withdrawn (if approved); suppressed and erased; the old function gone or checked; replay grants nothing twice.

**Web:** every card state, every return result, Page picker, consent line, no secret rendered.

**Real, staging, development app, owner present** (`fake` is refused outside development): connect, pick the test Page, confirm the subscription; send a lead with the Testing Tool and with a real form submitted by a role holder using their own details in a workspace allowed to hold them; check (a) the lead appears and the seconds it took, (b) box with call words ticked: phone and WhatsApp consent, (c) box without call words: shown, **no phone consent, no call**, (d) unticked: ask first, (e) delivery during a forced failure arrives later, (f) disconnect stops new leads and deletes the token. The dialer stays fake. Record which of the "unverified" points turned out true.

## 8. Instagram DMs (later; nothing exists)
**Scope:** connect an Instagram professional account; signed `messages` webhook; conversations in Chats; replies inside Meta's 24-hour window; drafts held for the owner by default; `human_agent` only for a person's own reply within 7 days, never automated; opt-out honoured at once; disclosure of automation where required; delete on request or when the business leaves; data separated per business. A message is not consent to be phoned.

**What blocks it:** no code; the separate app with its own configuration (`instagram_basic`, `instagram_manage_messages`; whether more Page permissions are needed is unverified); a professional account, linked to a Page; "allow access to messages" switched on in the Instagram app; a second account added as Instagram Tester; App Review (Advanced Access) before other businesses. Unverified: whether real messages arrive in development mode, the exact webhook envelope (accept both documented shapes), and the `human_agent` send format. Start after step 11, reusing connect, routing, inbox and disconnect. Earlier estimate: 3 to 4 days API plus 1.5 days web. It gets its own contract first.

## 9. Build plan (for approval)
Small pieces, in order. Each ends with its tests green and leaves every flag off.

| # | Piece | Flag | Tests |
|---|---|---|---|
| 0 | **Consent repair** (C1, C2, C6), worth doing even if the rest waits. The API sends the full disclaimer (evidence) and the labels of the **ticked** boxes; the database looks for call words only in the latter; if a label cannot be matched to its tick, no phone consent. Drop the old function and its unused repository method. Keep all keys and the ticked labels as evidence. New migration only. | none: a safety fix that only narrows grants | pgTAP cases above; update `226` and the catalog guard; `test_meta_consent_nov15.py`; website-form cases unchanged |
| 1 | Card honesty: `meta` is "coming soon" unless `META_LEADS_CONNECT` is on, so the dead button disappears. | `META_LEADS_CONNECT` | card tests for both states; web snapshot |
| 2 | Safe receiving (D1, D2, D3, D5): store lead, Page and form ids (no personal data) in an inbox, then answer 200; process off the event loop at once, so speed to lead stays; the worker retries; own rate rule. If the ids cannot be stored, answer an error so Meta retries. | `META_LEAD_PROVIDER` | batch, duplicate, failure and retry, rate rule; pgTAP for the inbox |
| 3 | Meta client and fake: code exchange, token check, Page list, subscribe, unsubscribe, lead and form reads, `appsecret_proof`, version bump. | none (nothing calls it) | request shapes; closed error words; no secrets in logs |
| 4 | Connection table (one active business per Page) and per-business token in the vault. | `META_LEADS_CONNECT` | pgTAP row security and uniqueness; vault write and delete |
| 5 | Connect, callback, Page list and select, with the paths in section 6. The callback keeps nothing if a permission is missing. | `META_LEADS_CONNECT` | state, roles, second factor where on, each refusal, flag off |
| 6 | App-level webhook `GET`/`POST /v1/webhooks/meta-leads`, routed by Page id (D4). Then retire the per-source path and `META_PAGE_TOKEN`. | `META_LEADS_CONNECT` | routing and isolation cases |
| 7 | Disconnect, deauthorize and data-deletion callbacks, dead-token state, a "Needs you" item, workspace erasure. | `META_LEADS_CONNECT` | signed requests, token deletion, erasure |
| 8 | Backfill since the last successful read, deduplicated by lead id; consent applied as for a live lead; **an old backfilled lead does not start an automatic call or message** (age limit to be approved). | `META_LEADS_BACKFILL` | window, dedupe, no outreach for old leads |
| 9 | Web screens 1 to 8 (second builder). | `META_CONNECT_SCREENS` | web tests; mock mode for review |
| 10 | Form wording verdict on the card and the consent line on a lead; the database function gives the verdict so web and grant cannot differ. | both above | verdict equals grant for a shared list of sentences |
| 11 | Real test on staging with the development app (section 7). | switched on for staging only | the checklist; findings written back here |
| 12 | App Review material: screen recording, permission reasons, deletion instructions. No feature code. | none | owner submits |

The earlier estimate for Lead Ads (about 2 days API plus 0.5 day web) was made before the gaps in section 3 were found; expect more, mainly for pieces 0 and 2.

### Decided before piece 0 (each only grants less; the recommendation of each was taken)
1. Only the words of the box the person ticked. 2. A withdrawn consent stays withdrawn until a person changes it (website form too). 3. A tick whose wording cannot be read grants nothing, WhatsApp included. 4. The word match is accepted; the verdict is shown later.

The questions as they were asked:
1. **"The wording the person ticked":** only the ticked box's own label (recommended: it can only grant less), or also the disclaimer body above it? With the first, a box saying just "I agree" under a body that mentions calls gives no phone consent.
2. **Withdrawn consent:** may a new tick restore it (as the code does now), or must it stay withdrawn until a person changes it (recommended)?
3. **A tick whose wording could not be read:** grant nothing, as on the website form (recommended)? Today WhatsApp is granted.
4. **Negative sentences** (C3): accept the word match and show the verdict to the shop (piece 10), or require our recommended sentence?

## 10. Meta documentation used
Under `developers.facebook.com`: `documentation/ads-commerce/marketing-api/guides/lead-ads/retrieving` and `.../quickstart/webhooks-integration` (read 30 Nov 2026) · `docs/graph-api/webhooks/getting-started` (read 30 Nov 2026: 200 answer, 36 hours of retries, batches up to 1,000, signature). Used through an earlier documentation pass of the same day: Facebook Login for Business, lead ads testing, Instagram Platform (overview, webhooks, Instagram API with Unified Login), Messenger Platform policy, Platform Terms, Developer Policies. The single callback address per webhook object (D4) is Meta's app dashboard model as we understand it; it was not re-read for this document.

## 11. What is built (branch `c1/meta-connect`)

### Where it is
| Part | Code |
|---|---|
| Consent repair | migration `20261231994300`; `app/lead_sources/meta.py` (every ticked box must be matched to its own words, else no `box_text`) |
| Meta client and fake | `meta_graph.py`, `meta_graph_fake.py`. Graph version `v25.0` (the one the WhatsApp client uses) |
| Tokens | `meta_secrets.py` over `connector_vault.py`: `sme-ws-<workspace>-conn-meta-leads` (Page token with its Page id) and `-conn-meta-leads-signin` (the sign-in token, at most an hour) |
| Connect, Pages, disconnect, Meta's signed calls, health check | `meta_connect.py`, `meta_routes.py`, `meta_wiring.py`; migrations `994400`, `994600` |
| Webhook, inbox, retries | `meta_inbox.py`; migration `994500`; the worker's pass (`app/scheduler/worker.py`, before the outreach step) |
| Card | `cards.py` (`_meta_connect_card`) |

### Routes (all answer 404 while `META_LEADS_CONNECT` is off)
| Route | Who | Answer |
|---|---|---|
| `POST /v1/tenants/{t}/lead-sources/meta/connect` | Owner, Admin; the authenticator code when they turned it on. With `JOBS` on the body needs `consent_confirmed: true` | `{authorize_url}` |
| `GET .../meta/pages` | Owner, Admin | `{items:[{id,name,selected}]}`. While a sign-in is fresh: the Pages it shared; afterwards the connected Page only |
| `POST .../meta/pages/{id}/select` | Owner, Admin (code as above) | `{id,name,selected}` |
| `POST .../meta/disconnect` (also `.../cards/meta/disconnect`) | Owner, Admin | the card |
| `GET /v1/integrations/meta-leads/callback` | public | 303 to `<web>/app/tenants/{t}/lead-sources?meta=connected\|denied\|missing_permission\|expired\|error`; a state that is not ours or is too old names no business: `<web>/app?meta=expired` |
| `GET`, `POST /v1/webhooks/meta-leads` | public | handshake; signed delivery -> `{ok:true}`, or 503 `meta_receiving_unavailable` when the ids cannot be kept |
| `POST /v1/webhooks/meta-leads/deauthorize` | public, `signed_request` | `{ok:true}` |
| `POST /v1/webhooks/meta-leads/data-deletion` | public, `signed_request` | `{url, confirmation_code}` |
| `GET /v1/webhooks/meta-leads/data-deletion/{code}` | public (the random code) | `{confirmation_code, status: completed\|in_progress, requested_at}` |

Refusals of the Page list and the choice (409 unless said): `not_connected`, `meta_signin_expired`, `meta_page_unavailable`, `meta_page_no_advertise`, `meta_page_taken`, `meta_disconnect_first`, `meta_permission_missing`, `meta_source_limit`, `meta_try_later` (429), `meta_unavailable` (502), `meta_secret_unavailable` (503). The assistant may read the Page list; connect, choose and disconnect at these paths are screen only.

### The card with Connect on
| State | `status` / `state` | What the web does today |
|---|---|---|
| Not connected | `not_connected` / `off`, action `oauth` | "Continue with Facebook" |
| Signed in, no Page yet | `connected` / `needs_attention`, headline "Choose your Page" | shows the Page list (it does so on a `connected` card) |
| Connected | `connected` / `waiting` or `connected` | "Manage", the chosen Page |
| Needs attention | `needs_attention`, problem `meta_token`, `meta_permission`, `meta_subscription`, `meta_removed`, `meta_leads_waiting`; fix `oauth` "Connect again" | "Continue with Facebook" again |
| Paused | `needs_attention` / `paused` | "Turn back on" |

The web reads only `?meta=connected` today; the other four results, and the new card words' translations, are piece 9. A lead source of kind `meta_lead_ads` made by hand does not make the card say connected.

### Rules the build adds
* A Page is tied to a business only by the server, after Meta listed it for the person who just signed in. A client cannot name a Page into its business.
* One Page per business: another Page needs Disconnect first. Connecting again renews the held Page without asking; if that Page is not among the Pages shared this time the result is `missing_permission` and nothing is stored.
* A Page that "needs attention" is still held; another business gets `meta_page_taken`.
* Retries: 1, 5, 15 minutes, 1, 3, 6, 12 hours, then daily; failed after 12 tries or 7 days of waiting. Meta's "slow down", a silent key store and a dead connection wait without counting a try. Connecting again queues failed leads again.
* **A lead stored more than 24 hours after Meta announced it starts no automatic call or message** (every standing rule gets a skipped item, reason `excluded`), and its arrival carries the time Meta announced it, so the 7-day call-back proof counts from then. The 24 hours is the builder's choice; piece 8's age limit is still to be approved.
* A ticked lead whose form cannot be read for a passing reason is tried twice more, then stored without the wording, so it grants nothing.
* Settings: with Connect on, `META_LEAD_PROVIDER` stays the master switch; the process refuses to start when a setting is missing or equals a WhatsApp setting. **The worker needs the same switch** (`META_LEADS_CONNECT`, `META_LEAD_PROVIDER`, `META_LEADS_APP_ID`, `META_LEADS_APP_SECRET`, `WORKSPACE_SECRETS`, and the secret store's read and delete rights), or nothing is retried and no expired token is deleted. The deploy scripts were not changed.

### To paste into the Meta development app (`<API>` is `PUBLIC_BASE_URL`)
| Meta field | Address |
|---|---|
| Valid OAuth redirect URI | `<API>/v1/integrations/meta-leads/callback` |
| Webhooks > Page: callback URL, with `META_LEADS_VERIFY_TOKEN`, field `leadgen` | `<API>/v1/webhooks/meta-leads` |
| Deauthorize callback URL | `<API>/v1/webhooks/meta-leads/deauthorize` |
| Data deletion request URL | `<API>/v1/webhooks/meta-leads/data-deletion` |

### Open before real use
1. **The sign-in is not tied to the browser that started it** (the Google Calendar connect has the same shape). The state proves which business and person STARTED it, not who finished it on Facebook: someone who sends their own sign-in link to another business's Page admin, and gets them to accept Facebook's screen, would be offered that admin's Pages. Recommended repair before other businesses use it: Facebook returns to a web route, which finishes with the signed-in person's own session (a new API route that takes `code` and `state` and requires the caller to be the state's person).
2. Not built: D6, pieces 8 to 12, the "Needs you" item and workspace erasure from piece 7 (erasing a workspace does not yet disconnect its Page or delete its tokens: Disconnect first).
3. The older per-source webhook path, `META_APP_SECRET` and `META_PAGE_TOKEN` are switched off by the flag but not deleted; delete them after the real test (step 11).
4. A lead that arrives while the real-data gate is closed is refused as for every source, and is not fetched again.
5. The API fetches leads in a thread after answering. On a host that slows a process between requests, that thread may wait and the worker's tick (about a minute) does the work; measure in step 11.

### Unverified about Meta (check in step 11)
The Graph version `v25.0` against the changelog; the permission list (and whether `ads_read` or `business_management` is also needed); `Authorization: Bearer` with `appsecret_proof` on these calls; the Login for Business dialog parameters, and the behaviour when the configuration issues a system-user token instead of a user token; that `debug_token` returns `scopes`, `user_id` and `expires_at` for it; that `/me/accounts` lists the shared Pages with `tasks` including `ADVERTISE`; the subscribe, list and unsubscribe answers of `subscribed_apps`; the error numbers mapped to token, permission and rate; the webhook envelope (`object: page`, `entry[].id` the Page); that deauthorize and data deletion arrive as a form field `signed_request` with `issued_at`, with the same app-scoped `user_id` that `debug_token` gives; whether test leads arrive while the app is in development mode.

## Change, 3 Dec (afternoon): what became of the leads a press queued (C2: read this)
Before: `{forms, found, added, already}` and `added` meant QUEUED, so a lead the worker then dropped (no phone, no e-mail) still showed as "1 new". Now (additive; migration `20261231996800`, pgTAP 328):
* `POST /v1/tenants/{t}/lead-sources/meta/fetch-recent` answers `{forms, found, added, already, outcome}`. `added` still means QUEUED. The call waits up to 2 s for the worker's first pass, so `outcome` is usually final already.
* `GET /v1/tenants/{t}/lead-sources/meta/fetch-recent` (Owner or Admin; no second factor; `Cache-Control: no-store`) answers `{outcome}` for the fetched leads of the last 24 hours. Poll it every 2 s after a press until `summary` is not `waiting`.
```json
{ "outcome": { "queued": 1, "pending": 0, "stored": 0,
               "skipped": { "no_contact": 1, "invalid": 0, "other": 0 },
               "summary": "nothing" | "waiting" | "all_stored" | "some_stored" | "none_stored",
               "reason": "no_contact" | "invalid" | "other" | null,
               "plain": "1 found, 0 added; 1 skipped: the form answers had no phone number or e-mail." } }
```
* `outcome` is `null` (never an error) when the database has no such function; the press itself still works.
* `summary`: `nothing` (queued 0: no lead since the connection), `waiting` (some are still being read), `all_stored`, `some_stored`, `none_stored` (everything queued was skipped). `reason` is the skip word with the highest count (null when nothing was skipped).
* Skip words: `no_contact` = the form answers hold no usable phone number and no e-mail (a name only, or only Meta's test placeholders); `invalid` = the phone or e-mail could not be read; `other` = Meta did not give the lead (refused / unreachable / expired). Plain sentences for the screen (English; use your own words in the app; a lead needs a phone number or an e-mail to be kept): no_contact "the form answers had no phone number or e-mail"; invalid "the phone number or e-mail could not be read"; other "Meta did not give the lead; try again". **Never show "N new" from `added` alone: show `stored`, and say what was skipped.**
* The card line "Waiting for the first lead" is TRUE while no lead has ever been stored; it is not stale.
* Meta's Lead Ads Testing Tool: a form that asks a phone gets `<test lead: dummy data for phone_number>`, which is a placeholder and not an answer, so the lead is `no_contact`; a form that asks an e-mail gets `test@fb.com` and IS stored, marked as a test (kept out of the counts and reports). The importer stays strict (no staging exception). To test end to end use a form with an e-mail question, or fill the form's preview with a real phone number.
* The worker logs the QUESTION NAMES of a lead it drops as `no_contact` (`meta: a lead had no phone and no e-mail: question names=full_name,...`; never a value).

### The Facebook card counts the leads on their way (3 Dec 2026; no migration: the status json already carried `waiting`)
`GET /lead-sources/cards` (and wherever a card is shown): every card has `pending_count` (int; 0 on every card except Facebook). On the Facebook card it is the number of leads Meta announced or a "Fetch recent leads" press queued that are still being read (inbox rows `waiting`, webhook and fetched together). While it is above 0 on a connected card: `detail` = "1 lead on the way" / "N leads on the way" (`text.detail` = `{code: "detail.leads_on_the_way", params: {n}}`) and `state` = `connected` (never `waiting`), so the card never says "Waiting for the first lead" while a lead is coming. When the worker has stored or dropped them the count falls to 0 and the card is as before (a dropped lead is NOT a received lead: see `outcome` above). Card JSON of the Facebook card, connected, 2 on the way:
```json
{ "kind": "meta", "title": "Facebook and Instagram lead ads", "status": "connected", "state": "connected", "headline": "Connected", "detail": "2 leads on the way",
  "text": { "detail": { "code": "detail.leads_on_the_way", "params": { "n": 2 } } }, "received_7d": 0, "received_count": 0, "received_total": 0, "last_lead_at": null,
  "pending_count": 2, "can_disconnect": true, "problem": null, ... }
```
Per lead there is no list (ids and answers are never shown): what became of the queued leads is the `outcome` object (queued / pending / stored / skipped by `no_contact`, `invalid`, `other`). `duplicate` is the press's `already` number (a lead stored once is not stored twice); `read_failed` is `other` (Meta did not give the lead; retried by the worker, then dropped).

## Change, 21 Dec 2026: "Test it" counts only its own press
"Added 2 leads" was shown after ONE new lead: the outcome counted every fetched lead of the last 24 hours. Now `POST .../meta/fetch-recent` answers the `outcome` of THIS press only, and `GET .../meta/fetch-recent` the outcome of the LATEST press (migration `20261231998610`, `meta_leads_fetch_outcome_since`). Shapes unchanged.
