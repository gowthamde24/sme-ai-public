# Privacy notice version 2026-12-11 (prepared 11 Dec 2026; NOT applied anywhere)

**What changes** (`apps/web/lib/legal/privacy-text.ts` and te/hi/kn; the processors list `app/dpdp/data/subprocessors.json`):
* A new paragraph, "Measuring our adverts" (owner approved the words on 11 Dec).
* The sentence before it, which said we use no advertising and no analytics and that our cookies only keep you signed in, now says that of **the app**, and names the website's one exception. **This sentence is new wording and needs the owner's yes.**
* The "Website visitors" row names the second box.
* Meta's entry in the processors list names advert measurement.

**What must change together at release:** the web (`LEGAL_VERSION` 2026-12-11) and the API's `PRIVACY_VERSION` **and `TERMS_VERSION`** (one number for both documents: the web sends it as the accepted terms version). Production declares both in `deploy/settings/production/api.env`, and `deploy/production.sh` has a default for `PRIVACY_VERSION`: move them in the release's settings change, not before (a web with the new number and an API with the old refuses new acceptances).

**Effect on existing acceptances:** a person who accepted 2026-12-02 has not accepted 2026-12-11; nobody is stopped unless `POLICY_ENFORCE` is on (off in production).
