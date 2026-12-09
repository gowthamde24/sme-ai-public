import { describe, expect, it } from "vitest";

import { frameLangFor, htmlLangFor } from "./html-lang";

describe("htmlLangFor", () => {
  it("reads the language from the address prefix", () => {
    expect(htmlLangFor("/te")).toBe("te");
    expect(htmlLangFor("/te/pricing")).toBe("te");
    expect(htmlLangFor("/hi/help/languages?x=1")).toBe("hi");
    expect(htmlLangFor("/kn?x=1")).toBe("kn");
    expect(htmlLangFor("/ta/contact")).toBe("ta");
    expect(htmlLangFor("/te/pricing", "hi")).toBe("te"); // the address wins over the cookie
  });
  it("is English for English pages, the app, and look-alike words", () => {
    for (const p of ["/pricing", "/app/tenants/x", "/tech", "/hindi", "/kn-x", "/privacy-x", null, undefined, ""]) expect(htmlLangFor(p as string | null | undefined, "te"), String(p)).toBe("en");
    for (const p of ["/", "/terms"]) expect(htmlLangFor(p)).toBe("en"); // no choice made
  });
  it("takes the cookie's language on the pages whose words follow it: the home page and the legal pages", () => {
    for (const p of ["/", "/?ref=x", "/landing", "/privacy", "/terms", "/data-deletion", "/refund-policy", "/acceptable-use/policy"]) expect(htmlLangFor(p, "kn"), p).toBe("kn");
  });
});

describe("the sign-in, sign-up, set-up and account pages speak the person's language (9 Dec 2026)", () => {
  it("take the cookie's language, but never Tamil (the app has none)", () => {
    for (const p of ["/login", "/login?next=/app", "/signup", "/signup/check-email", "/setup", "/auth/mfa", "/auth/forgot"]) {
      expect(htmlLangFor(p, "te"), p).toBe("te");
      expect(htmlLangFor(p, "kn"), p).toBe("kn");
      expect(htmlLangFor(p, "ta"), p).toBe("en");
      expect(htmlLangFor(p), p).toBe("en");
    }
    expect(htmlLangFor("/loginx", "te")).toBe("en");
    expect(htmlLangFor("/app/tenants/x", "te")).toBe("en");
  });
});

describe("frameLangFor (the cookie notice)", () => {
  it("speaks the page's own language on the public site", () => {
    expect(frameLangFor("/te/pricing", "en")).toBe("te");
    expect(frameLangFor("/", "hi")).toBe("hi");
    expect(frameLangFor("/pricing", "hi")).toBe("en");
  });
  it("speaks the visitor's choice in the app, at sign-in and when there is no address", () => {
    for (const p of ["/app/tenants/x", "/login", "/signup", "/setup", "/staff", null, undefined]) expect(frameLangFor(p as string | null | undefined, "kn"), String(p)).toBe("kn");
  });
});
