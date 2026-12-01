# Meta Lead Ads (then Instagram DMs): what exists, what is missing, the build plan

Status: **plan for approval, 30 Nov 2026. No feature code has been written from it.** Facts about our code were read at commit `6e9798d0`; nothing was run, and no call was made to Meta. Facts about Meta come from its public documentation; "unverified" means no page that was read settled it. Related: `lead-sources.md`, `lead-sources-v2.md`.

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

## 3. Gaps found in what exists (from reading the code)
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

### To decide before piece 0
1. **"The wording the person ticked":** only the ticked box's own label (recommended: it can only grant less), or also the disclaimer body above it? With the first, a box saying just "I agree" under a body that mentions calls gives no phone consent.
2. **Withdrawn consent:** may a new tick restore it (as the code does now), or must it stay withdrawn until a person changes it (recommended)?
3. **A tick whose wording could not be read:** grant nothing, as on the website form (recommended)? Today WhatsApp is granted.
4. **Negative sentences** (C3): accept the word match and show the verdict to the shop (piece 10), or require our recommended sentence?

## 10. Meta documentation used
Under `developers.facebook.com`: `documentation/ads-commerce/marketing-api/guides/lead-ads/retrieving` and `.../quickstart/webhooks-integration` (read 30 Nov 2026) · `docs/graph-api/webhooks/getting-started` (read 30 Nov 2026: 200 answer, 36 hours of retries, batches up to 1,000, signature). Used through an earlier documentation pass of the same day: Facebook Login for Business, lead ads testing, Instagram Platform (overview, webhooks, Instagram API with Unified Login), Messenger Platform policy, Platform Terms, Developer Policies. The single callback address per webhook object (D4) is Meta's app dashboard model as we understand it; it was not re-read for this document.
