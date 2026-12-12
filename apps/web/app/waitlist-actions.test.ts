import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const postWaitlist = vi.fn();
vi.mock("@/lib/api/waitlist", () => ({ postWaitlist: (v: unknown, who: unknown) => postWaitlist(v, who) }));
const allow = vi.fn(() => true);
vi.mock("@/lib/site/lead-limit", () => ({ sharedLeadLimiter: () => ({ allow }) }));
const jar: Record<string, string> = {};
vi.mock("next/headers", () => ({
  headers: async () => ({ get: (n: string) => (n === "x-forwarded-for" ? "203.0.113.9" : n === "user-agent" ? "Mozilla/5.0 (Linux; Android 14) Chrome/131" : null) }),
  cookies: async () => ({ get: (n: string) => (n in jar ? { value: jar[n] } : undefined) }),
}));

import { joinWaitlist } from "./waitlist-actions";

const form = { name: "Lakshmi", businessType: "textiles", city: "Guntur", contact: "owner@shop.example", language: "en", consent: true, marketingOptIn: false, website: "" };
beforeEach(() => {
  vi.clearAllMocks();
  allow.mockReturnValue(true);
  postWaitlist.mockResolvedValue({ ok: true });
});
afterEach(() => vi.unstubAllEnvs());

describe("joinWaitlist (job DQ)", () => {
  it("posts a checked record to the API when the waitlist is on (WAITLIST=1, or unset in website mode)", async () => {
    vi.stubEnv("WAITLIST", "1");
    expect(await joinWaitlist(form)).toEqual({ ok: true });
    expect(postWaitlist).toHaveBeenCalledWith({ name: "Lakshmi", businessType: "textiles", city: "Guntur", phone: null, email: "owner@shop.example", language: "en", marketingOptIn: false }, { token: undefined, ip: "203.0.113.9", ad: null });
    vi.unstubAllEnvs();
    vi.stubEnv("SITE_MODE", "website");
    vi.stubEnv("WAITLIST_API_BASE", "https://api.stack19.com");
    postWaitlist.mockClear();
    expect(await joinWaitlist(form)).toEqual({ ok: true });
    expect(postWaitlist).toHaveBeenCalledTimes(1);
  });

  it("the live website without WAITLIST_API_BASE sends nothing, even with WAITLIST=1 or unset (the address built into the image is staging's)", async () => {
    vi.stubEnv("SITE_MODE", "website");
    for (const value of ["1", ""]) {
      vi.stubEnv("WAITLIST", value);
      expect(await joinWaitlist(form)).toEqual({ ok: false, error: "down" });
    }
    vi.stubEnv("WAITLIST", "1");
    vi.stubEnv("WAITLIST_API_BASE", "https://sme-api-staging.example.com"); // a staging address is refused too
    expect(await joinWaitlist(form)).toEqual({ ok: false, error: "down" });
    expect(postWaitlist).not.toHaveBeenCalled();
  });

  it("is off in the usual mode: it sends nothing and says it could not", async () => {
    expect(await joinWaitlist(form)).toEqual({ ok: false, error: "down" });
    vi.stubEnv("WAITLIST", "off");
    vi.stubEnv("SITE_MODE", "website");
    expect(await joinWaitlist(form)).toEqual({ ok: false, error: "down" });
    expect(postWaitlist).not.toHaveBeenCalled();
  });

  it("mock keeps nothing: good answer, no call", async () => {
    vi.stubEnv("WAITLIST", "mock");
    expect(await joinWaitlist(form)).toEqual({ ok: true });
    expect(postWaitlist).not.toHaveBeenCalled();
  });

  it("checks every field first: a bad form is refused with the reason and never reaches the API or the limiter", async () => {
    vi.stubEnv("WAITLIST", "1");
    expect(await joinWaitlist({ ...form, contact: "x" })).toEqual({ ok: false, error: "contact" });
    expect(await joinWaitlist({ ...form, name: "" })).toEqual({ ok: false, error: "name" });
    expect(await joinWaitlist({ ...form, city: "" })).toEqual({ ok: false, error: "city" });
    expect(await joinWaitlist({ ...form, consent: false })).toEqual({ ok: false, error: "consent" }); // "Join early access": no ticked consent box, no entry
    expect(await joinWaitlist({ ...form, consent: undefined })).toEqual({ ok: false, error: "consent" });
    expect(await joinWaitlist({ ...form, consent: "true" })).toEqual({ ok: false, error: "consent" });
    expect(await joinWaitlist(undefined)).toEqual({ ok: false, error: "name" });
    expect(postWaitlist).not.toHaveBeenCalled();
    expect(allow).not.toHaveBeenCalled();
  });

  it("the hidden field is the bots' trap: a quiet success that stores nothing", async () => {
    vi.stubEnv("WAITLIST", "1");
    expect(await joinWaitlist({ ...form, website: "https://spam.example" })).toEqual({ ok: true });
    expect(postWaitlist).not.toHaveBeenCalled();
  });

  it("an address that tried too often is told to wait", async () => {
    vi.stubEnv("WAITLIST", "1");
    allow.mockReturnValue(false);
    expect(await joinWaitlist(form)).toEqual({ ok: false, error: "rate" });
    expect(allow).toHaveBeenCalledWith("203.0.113.9");
    expect(postWaitlist).not.toHaveBeenCalled();
  });

  it("with the check on, a real post hands the token and the address to the call (which knows where the token goes); no usable token means no call at all", async () => {
    vi.stubEnv("WAITLIST", "1");
    vi.stubEnv("TURNSTILE_SITE_KEY", "1x00000000000000000000AA");
    for (const turnstileToken of [undefined, "short", 5]) expect(await joinWaitlist({ ...form, turnstileToken })).toEqual({ ok: false, error: "check" });
    expect(postWaitlist).not.toHaveBeenCalled();
    expect(await joinWaitlist({ ...form, turnstileToken: "a-token-from-the-box" })).toEqual({ ok: true });
    expect(postWaitlist).toHaveBeenCalledWith(expect.objectContaining({ name: "Lakshmi" }), { token: "a-token-from-the-box", ip: "203.0.113.9", ad: null });
  });

  it("hands the API's answer back (a rate limit or a down API is not a thank-you)", async () => {
    vi.stubEnv("WAITLIST", "1");
    postWaitlist.mockResolvedValue({ ok: false, error: "down" });
    expect(await joinWaitlist(form)).toEqual({ ok: false, error: "down" });
  });
  it("the optional ad tick: its id, the page without its query, the visitor's own user agent and Meta's cookies go with the post; no tick, nothing (docs/contracts/ad-measurement.md)", async () => {
    vi.stubEnv("WAITLIST", "1");
    jar._fbp = "fb.1.1733900000000.1234567890";
    postWaitlist.mockResolvedValue({ ok: true });
    const base = { name: "Lakshmi", businessType: "textiles", city: "Guntur", contact: "owner@shop.example", language: "en", consent: true, turnstileToken: "a-token-from-the-box" };
    await joinWaitlist({ ...base, adMeasurement: { consent: true, eventId: "7c0e2f6a-1111-2222", pageUrl: "https://stack19.com/?fbclid=AbC_1&utm_source=x", fbclid: "AbC_1", arrivalMs: 1733900001234 } });
    expect(postWaitlist).toHaveBeenLastCalledWith(expect.anything(), expect.objectContaining({ ad: { event_id: "7c0e2f6a-1111-2222", page_url: "https://stack19.com/", user_agent: "Mozilla/5.0 (Linux; Android 14) Chrome/131", fbc: "fb.1.1733900001234.AbC_1", fbp: "fb.1.1733900000000.1234567890" } }));
    jar._fbc = "fb.1.1733800000000.FromCookie";
    await joinWaitlist({ ...base, adMeasurement: { consent: true, eventId: "7c0e2f6a-1111-2222", pageUrl: "https://stack19.com/", fbclid: "AbC_1", arrivalMs: 1733900001234 } });
    expect(postWaitlist).toHaveBeenLastCalledWith(expect.anything(), expect.objectContaining({ ad: expect.objectContaining({ fbc: "fb.1.1733800000000.FromCookie" }) })); // the cookie wins
    await joinWaitlist({ ...base, adMeasurement: { consent: false, eventId: "7c0e2f6a-1111-2222", pageUrl: "https://stack19.com/" } });
    expect(postWaitlist).toHaveBeenLastCalledWith(expect.anything(), expect.objectContaining({ ad: null }));
    await joinWaitlist({ ...base, adMeasurement: { consent: true, eventId: "short", pageUrl: "https://stack19.com/" } });
    expect(postWaitlist).toHaveBeenLastCalledWith(expect.anything(), expect.objectContaining({ ad: null }));
    delete jar._fbp;
    delete jar._fbc;
  });
});
