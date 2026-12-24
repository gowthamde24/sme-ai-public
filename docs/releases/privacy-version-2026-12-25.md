# Privacy notice and Terms, version 2026-12-25 (prepared 23 Dec 2026 as 2026-12-23; wording approved by the owner 24 Dec 2026; applied only with the owner's typed release line)

**What changes** (`apps/web/lib/legal/privacy-text*.ts`, `terms-text*.ts`; the public answer of `GET /v1/privacy/subprocessors`):
* The texts and the public list say what KIND of partner handles data, for what, with which data and in which country. The partner's name is no longer printed. Meta keeps its name, its row and its paragraphs word for word.
* New sentence: a person can ask by e-mail which companies received their data, and we tell them (how: `docs/runbooks/privacy-rights.md`).
* Where the texts say that some partners may work outside India, e-mail is now named next to AI and speech. The list already said so (United States).
* The "Calls" row says what is kept when a call finds every line busy (PR #1722, `docs/contracts/caller-number.md`): the full number, until the call is marked done and at most 14 days; the missed call itself stays in the call list with its time and the last three digits, as long as the workspace exists.
* The Terms no longer say that a speech service of the hosting partner runs in the location of its settings: no setting declared for production or staging switches one on (`app/voice/factory.py`). If one is ever switched on, the Terms and the list must say so first.
* Cashfree is new in the list, with its name: the Terms already name it and a payer sees it on the payment page. Name and seat checked on 23 Dec 2026 in its own privacy policy (cashfree.com/privacypolicy, updated 27 Aug 2026) and in the Reserve Bank of India's list of authorised payment aggregators. The policy says data is processed in India; it also has a general clause that data may be moved to other countries. The row holds what `app/billing/cashfree.py` sends.
* The logo row in the website footer stays (owner, 23 Dec 2026).
* The Telugu, Hindi and Kannada lines are drafts.

**The list.** `app/dpdp/data/subprocessors.json` keeps the real names, for us. The route answers `public_subprocessors()`, which is built field by field from it. The shape is unchanged, so an older website reads the new answer and this website reads an older API's answer (it then still shows the older API's names).

**What must change together at release** (one number for both documents, as for 2026-12-22): the website and the app (`LEGAL_VERSION`), the API's `PRIVACY_VERSION` and `TERMS_VERSION` (declared in `deploy/settings/production/api.env`), and the terms and privacy version in the database's sign-up settings. The acceptable-use version stays 2026-12-14. If the release is on a later day and the owner wants that day as the number, change it in all these places before the merge.

**Order (planner, 24 Dec 2026): the website and the app first, then the database's two settings and the API built from the SAME commit, within one minute.** Too little is the safer mistake: in that minute a person who reads the new page is stamped 2026-12-22 and simply counts as "not yet accepted" for 2026-12-25; the other way round we would record consent to a text they never saw. No form breaks: the waitlist reads the API's version when it sends (`lib/api/waitlist.ts`), the demo form reads again on a 409, `/app/accept` says the text changed and reloads, sign-up is closed. **The partner list on `/privacy` comes from the API** (`public_subprocessors()`), so until the API switches the new page shows the old partner names; the list is also kept up to 5 minutes by the web server and a browser. So: purge the page cache in front of the website (Cloudflare) right AFTER the API is at 100%, and read `/privacy` and `GET /v1/privacy/subprocessors` again.

**The busy-line missed call must not start before this text is live.** It has its own switch, `REFUSED_CALLS_RECORD` (`app/config.py`, off by default and not declared for production): it is switched on only after this version is live on the website, the app and the API. The text may be live before the feature: it then describes something that does not happen yet.

**Effect on existing acceptances:** a person who accepted 2026-12-22 has not accepted 2026-12-25, and `needs_acceptance` says so; nobody is stopped unless `POLICY_ENFORCE` is on (it is not declared for production, and the default is off). No consent, gate or switch changes here.

**Way back:** the previous API revision and the previous web revisions together, and the database's two settings back to 2026-12-22. Acceptances already recorded stay as evidence.
