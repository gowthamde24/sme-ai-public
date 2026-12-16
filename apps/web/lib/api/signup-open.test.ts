import { describe, expect, it } from "vitest";

import { parseSignupStatus } from "./signup-open";

describe("sign-up status: C1's answer, checked", () => {
  it("reads what is still missing", () => {
    expect(parseSignupStatus({ open: true, terms_version: "2026-11-26", privacy_version: "2026-11-26", aup_version: "2026-11-30", email_confirmed: true, email_blocked: false, consent_done: false, phone_verified: false, trial_claimed: false })).toMatchObject({ open: true, consentDone: false, phoneVerified: false, termsVersion: "2026-11-26", aupVersion: "2026-11-30" });
  });
  it("C1's #1528: free_start_paise is what THIS person would get (₹30 e-mail-only, the full amount with a phone, null while a phone is required); anything else is null", () => {
    const base = { open: true, terms_version: "2026-11-26", privacy_version: "2026-11-26", aup_version: "2026-11-30", phone_required: false };
    expect(parseSignupStatus({ ...base, free_start_paise: 3000 })).toMatchObject({ phoneRequired: false, freeStartPaise: 3000 });
    expect(parseSignupStatus({ ...base, phone_required: true, free_start_paise: null })).toMatchObject({ phoneRequired: true, freeStartPaise: null });
    for (const odd of [undefined, "3000", -1, 1.5, 1e12]) expect(parseSignupStatus({ ...base, free_start_paise: odd }).freeStartPaise, String(odd)).toBeNull();
  });
  it("a version that is not a plain version, or no body, is refused", () => {
    expect(() => parseSignupStatus({ open: true, terms_version: "<x>", privacy_version: "1", aup_version: "1" })).toThrow();
    expect(() => parseSignupStatus({ open: true, terms_version: "1", privacy_version: "1" })).toThrow(); // without the acceptable-use version it could not be recorded
    expect(() => parseSignupStatus(null)).toThrow();
  });
});
