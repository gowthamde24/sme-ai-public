# Privacy notice and Terms, version 2026-12-26 (prepared 25 Dec 2026; WAITS for the owner: he reads the English sentences, then types the site line)

**What changes** (`apps/web/lib/legal/privacy-text*.ts`, `terms-text*.ts`, `app/dpdp/data/subprocessors.json`):
* The "Calls" row no longer says that a caller's number is kept "only" so that the business can call. The 14 days are for the number kept for a call back. A caller who books a visit is saved as a contact with the number (`call_visit_book`, live before this version), so section 5 now says that this number stays in the customer list.
* Four new rows: photos for a caller (`CALL_SAMPLES`), booking confirmations (`VISIT_CONFIRM_WHATSAPP`), questions without an answer (`COULD_NOT_ANSWER`), connecting a caller to the business's phone (`CALL_HAND_OVER`). Each begins with "if", so it is true while the switch is off.
* Section 5: three new lines (the number in the customer list; the questions 90 days, and an answered one as part of the notes, whose saved versions stay until the workspace is deleted; the mobile number for connected calls).
* Terms, section 3: one sentence about the phone that callers are connected to.
* The phone partner's purpose and data name the connected call.
* The Telugu, Hindi and Kannada lines are drafts, not read by a native speaker.

**Not said on purpose:** that nothing is listened to or written down once the caller is connected. One real transfer has to prove it first; then: "Once the caller is connected to you, we do not listen to the call or write down what is said."

**What must change together at release:** as for 2026-12-25 (`privacy-version-2026-12-25.md`: the places, the order, the page cache, the check afterwards). In this commit: `LEGAL_VERSION`, `LEGAL_UPDATED`, `deploy/settings/production/api.env` (`PRIVACY_VERSION`, `TERMS_VERSION`), the default in `deploy/production.sh`, the partner list. By hand at the release: the two sign-up settings of the database. The acceptable-use version stays 2026-12-14. If the owner wants the release day as the number, change it in all these places before the merge.

**The four switches stay off until this text is live on the website, the app and the API.** `COULD_NOT_ANSWER` also needs the hourly deletion after 90 days and the table in the export.

**Effect on existing acceptances and the way back:** as for 2026-12-25, with 2026-12-25 as the version to go back to.
