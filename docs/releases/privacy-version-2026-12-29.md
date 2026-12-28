# Privacy notice and Terms, version 2026-12-29 (prepared 28 Dec 2026; WAITS for the owner's typed release line; release B, do-not-call)

**What changes** (`apps/web/lib/legal/privacy-text*.ts`): one added sentence in the "Calls" row and one added retention entry, in all four languages: a caller's full number is also kept when we are not sure whether they asked not to be called, until the business has answered that question, at most 14 days; until then we do not call that number automatically. The English wording was approved by the owner on 27 Dec 2026 (through the planner), with "unsaved" dropped; Telugu, Hindi and Kannada follow it and are drafts. The Terms do not change; the two share one number. Old and new text side by side: `~/Desktop/stack19-jobs/reports/privacy-refusal-for-owner.md`.

**What must change together at release** (one number for both documents; the date is the planned release day, move it everywhere below if the day changes):
* the website and the app: `LEGAL_VERSION` and `LEGAL_UPDATED` in `apps/web/lib/legal/version.ts` (one commit builds both);
* the API: `PRIVACY_VERSION` and `TERMS_VERSION` in `deploy/settings/production/api.env`, the default in `deploy/production.sh`, and `version` / `updated_on` in `services/ai-api/app/dpdp/data/subprocessors.json`;
* the database: the terms and privacy version in the sign-up settings (two settings, set in the release step, not in code).
The acceptable-use version stays 2026-12-14.

**Order (planner, 28 Dec 2026), release B:**
1. Migration 998861 first (the database part of "Did they ask not to be called?").
2. The website and the app web (one commit: `LEGAL_VERSION`, `LEGAL_UPDATED`, the privacy text, the refusal screens).
3. Then, within one minute: the database's two sign-up settings (terms and privacy version) and the API built from the SAME commit (`PRIVACY_VERSION`, `TERMS_VERSION`, `subprocessors.json`).
4. Then purge the page cache in front of the website, after the API is at 100%.
Too little is the safer mistake: in the gap a person who reads the new page is stamped with the old version and simply counts as "not yet accepted" for the new one; the other way round we would record consent to a text they never saw. The partner list on `/privacy` comes from the API, so until the API switches the page shows the old list for a few minutes.

**The new web against the OLD API with 998861 already in the database (step 2 before step 3): checked by tests.** The refusal item kind (`refusal_to_check`) only appears when the API sends it, and the call page block only when `refusal_check` is in `GET /calls/{id}`; an API without them draws nothing and shows no error (`refusal-check.test.tsx`: the field parses to null when absent; the Today row never exists without the item). `calls_now` and `people` absent: the older words are used. The answer buttons post to `POST /calls/{id}/refusal-answer`, which the old API does not have, but no button exists without the field. So the new web can go first.

**Way back:** the previous API revision and the previous web revisions together, and the database's two settings back to 2026-12-26. The migration stays (it adds, nothing the old code reads is changed). Acceptances already recorded stay as evidence.

**Effect on existing acceptances:** a person who accepted 2026-12-26 has not accepted 2026-12-29 and counts as "not yet accepted"; nobody is stopped unless `POLICY_ENFORCE` is on. Nothing here is live until the owner types the release line.
