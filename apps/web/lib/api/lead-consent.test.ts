import { describe, expect, it } from "vitest";

import { parseLeadConsent } from "./lead-consent";

describe("a lead's permission to contact", () => {
  it("reads C1's answer (the review shop's example)", () => {
    expect(parseLeadConsent({ phone: "granted", whatsapp: "granted", changed_at: "2026-12-22T04:30:00Z", via: "facebook_form", words: "Yes, call me or message me on WhatsApp about my enquiry." })).toEqual({
      phone: "granted",
      whatsapp: "granted",
      changedAt: "2026-12-22T04:30:00Z",
      via: "facebook_form",
      words: "Yes, call me or message me on WhatsApp about my enquiry.",
    });
  });
  it("never shows an old yes: no words once nothing is granted, whatever is sent", () => {
    expect(parseLeadConsent({ phone: "withdrawn", whatsapp: "unknown", changed_at: null, via: "call", words: "Yes, call me" }).words).toBeNull();
  });
  it("an erased person, or values the web does not know, read as unknown, never as a yes", () => {
    expect(parseLeadConsent({ phone: "unknown", whatsapp: "unknown", changed_at: null, via: null, words: null })).toEqual({ phone: "unknown", whatsapp: "unknown", changedAt: null, via: null, words: null });
    expect(parseLeadConsent({ phone: "yes", whatsapp: true, changed_at: "not a time", via: "pigeon" })).toEqual({ phone: "unknown", whatsapp: "unknown", changedAt: null, via: "other", words: null });
    expect(parseLeadConsent(null).phone).toBe("unknown");
  });
});
