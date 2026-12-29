/**
 * The version of the Terms of Use AND the Privacy Policy (one number for both: they are accepted together at sign-up, and the database records one `terms_version`
 * with the time, `public.terms_acceptances`). A new text means a new version here, never an edit under the same name. Format of the database: `^[a-z0-9][a-z0-9.-]{0,29}$`.
 * 2026-12-30: the Terms and the refund page AWAIT THE OWNER (six sentences: extra lines, automatic WhatsApp replies after the free ones, WhatsApp's fees paid directly to Meta, what happens without credits); the Privacy notice says that photos customers send on WhatsApp are saved for 90 days (English approved by the owner on 29 Dec 2026; te/hi/kn drafts). Places and order: docs/releases/legal-version-2026-12-30.md.
 * 2026-12-29: WAITS FOR THE OWNER'S RELEASE LINE (release B, do-not-call; the date is the planned release day: move it in all the places of docs/releases/privacy-version-2026-12-29.md if the day changes). The Privacy notice says that a caller's full number is also kept when we are not sure whether they asked not to be called, until the business has answered, at most 14 days, and that we do not call it automatically meanwhile (English approved by the owner on 27 Dec 2026; te/hi/kn drafts).
 * 2026-12-26: WAITS FOR THE OWNER'S APPROVAL. The Privacy notice says what is kept and sent when photos go to a caller, a booking is confirmed on WhatsApp, a question had no answer, or a caller is connected to the business's phone, and that the number of a caller who books or gets photos stays in the customer list; the Terms get one sentence (docs/releases/privacy-version-2026-12-26.md). The API's TERMS_VERSION and PRIVACY_VERSION and the two sign-up settings of the database move to this value in the SAME step.
 * 2026-12-25: wording approved by the owner on 24 Dec 2026 (legal-names-for-owner.md; the date is the release day, moved from the prepared 2026-12-23): the Privacy notice and the Terms say what KIND of partner handles data and in which country, no longer the partner's name (Meta stays named), and that a person can ask us which companies received their data (docs/releases/privacy-version-2026-12-25.md). The API's TERMS_VERSION and PRIVACY_VERSION and the two sign-up settings of the database move to this value in the SAME step.
 * 2026-12-22: the privacy notice says what we keep when a shop connects its Facebook Page. The Terms did not change; the two share one number. The API's TERMS_VERSION and PRIVACY_VERSION and the two sign-up settings of the database move to this value in the SAME hour (C1, owner line LEGAL-VERSIONS-2).
 * 2026-12-14: the Terms for launch (pay per use, 30 days' notice before we stop the service, unused paid credits refunded only if we stop the service or charge by mistake, the data facts C1 checked; the DPDP review line waits for the owner's signature), and the privacy notice's option B (the ad-measurement box on the sign-up form) with the waitlist row in the past tense (owner, 14 Dec 2026). The API's TERMS_VERSION and PRIVACY_VERSION move to this value in the SAME release (C1).
 * 2026-12-11: the privacy notice describes advert measurement for the early-access form (docs/releases/privacy-version-2026-12-11.md). The API's TERMS_VERSION and PRIVACY_VERSION move to this value in the SAME release.
 * 2026-12-02: the privacy text and this version approved together by the owner (5 Dec 2026, release 6); the API's TERMS_VERSION and PRIVACY_VERSION move to the same value in the production settings.
 * 2026-11-30: the Acceptable Use Policy approved by the owner and published (/acceptable-use/policy). The Terms' two numbers are confirmed by the owner (a workspace is deleted within 30 days of the request; 7 days' notice before Free Early Access ends, data downloadable meanwhile) and their "draft" notes are gone; the data-deletion page says the 30 days too. The API's TERMS_VERSION and PRIVACY_VERSION must move with this.
 * 2026-11-26: the telephony provider named in the phone-number documents line (privacy notice, all four languages) and in the Terms is VoiceLink, not Plivo (the processors list itself is read from the API); the owner's dated review of the text is NOT renewed by this change. Job DQ (2026-10-27): the Privacy notice was rewritten for India's DPDP Act (what data and why, the two purposes, the processors read from the API, abroad, how long, rights and withdrawal, the Grievance Officer and the Data Protection Board, a breach): a MATERIAL change, so the version moves and every account is asked to accept it again; C1's consent records and `GET /v1/privacy/notice` carry the same number.
 * Job DM (2026-10-25): the free trial is 14 days, counted from the day the workspace's WhatsApp is connected (owner decision of 25 October); the Terms text and its summary say so.
 * Job DB (2026-10-24): the texts were rewritten from the owner's facts (Stack19, Mumbai hosting, the four addresses, the trial). Job DD (2026-10-24.2): the response times became two, 7 days to access, correct or erase and 30 days for any other grievance.
 */
export const LEGAL_VERSION = "2026-12-30";

/** The day the texts were last changed, shown on every legal page as "Last updated". Moves together with LEGAL_VERSION. ISO date. */
export const LEGAL_UPDATED = "2026-12-30";

/**
 * A page that changed on its own carries its own version and date. The data-deletion page is not part of what is ACCEPTED at sign-up (that is LEGAL_VERSION, which the API's TERMS_VERSION must equal), so correcting it must not move that number.
 * 2026-12-22: the data-deletion page names the connected Facebook Page; the Acceptable Use Policy did not change, so it keeps 2026-12-14, the number the database holds for it.
 * 2026-12-07: the summary said the account is deleted after 14 days; it is 7 (the database's cooling-off, and the page's own text).
 */
export const PAGE_REVISIONS: Partial<Record<string, string>> = { "data-deletion": "2026-12-22", aup: "2026-12-14" };

/**
 * While true, the legal pages show a "Draft, pending legal review" banner. Job DB: the owner asked for the pages to carry no such line (Meta and Google read them), so it is false; "pending lawyer review" is said in the report
 * of the job, and the DPDP legal review is still the owner's to commission (docs-private/pre-pilot-checklist.md). Setting it back to true brings the banner back everywhere; nothing else needs to change.
 */
export const LEGAL_IS_DRAFT = false;

/** Texts that are DRAFTS until the owner approves them (owner, 12 Nov 2026): their page always shows the "Draft, pending legal review" banner, is never indexed, and exists only where LEGAL_DRAFT_PAGES is on (staging). */
export const DRAFT_DOC_IDS: readonly string[] = []; // (the Acceptable Use Policy was the last: approved by the owner, 30 Nov 2026)
