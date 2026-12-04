import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// one door to the API for all three steps (the check box, the policy versions, the form): so a test sees every call and its order
const api = vi.fn();
vi.mock("@/lib/api/client", async (original) => ({ ...(await original<typeof import("@/lib/api/client")>()), apiPublicRequest: (path: string, init?: unknown) => api(path, init) }));
const allow = vi.fn(() => true);
vi.mock("@/lib/site/lead-limit", () => ({ sharedLeadLimiter: () => ({ allow }) }));
vi.mock("next/headers", () => ({ headers: async () => ({ get: (n: string) => (n === "x-forwarded-for" ? "203.0.113.9" : null) }) }));

import { ApiRequestError } from "@/lib/api/client";

import { requestTalk } from "./public-actions";

const SITE_KEY = "1x00000000000000000000AA"; // Cloudflare's published test site key (public)
const form = { name: "Lakshmi", contact: "owner@shop.example", type: "textiles", time: "morning", what: "sarees", consent: true, lang: "en", website: "", turnstileToken: "a-token-from-the-box" };
const paths = () => api.mock.calls.map((c) => c[0] as string);
const NOTICE = { privacy_version: "p1" }; // an older API: it does not say where the token goes
const answers = (over: Record<string, () => unknown> = {}) => (path: string) => {
  const table: Record<string, () => unknown> = { "/v1/privacy/notice": () => NOTICE, "/v1/public/turnstile/verify": () => ({ ok: true }), "/v1/policies/current": () => ({ terms: { version: "t1" }, privacy: { version: "p1" } }), "/v1/public/contact": () => ({ status: "received", reference: "TQ-1A2B3C4D" }), ...over };
  return Promise.resolve().then(() => table[path]());
};
const open = () => {
  vi.stubEnv("TALK_FORM", "1");
  vi.stubEnv("TURNSTILE_SITE_KEY", SITE_KEY);
};

beforeEach(() => {
  vi.clearAllMocks();
  allow.mockReturnValue(true);
  api.mockImplementation(answers());
  for (const k of ["TALK_FORM", "WAITLIST", "WAITLIST_API_BASE", "TURNSTILE_SITE_KEY", "SITE_MODE"]) vi.stubEnv(k, "");
});
afterEach(() => vi.unstubAllEnvs());

describe("requestTalk: the form's own switch", () => {
  it("is off unless TALK_FORM says otherwise, in both modes, whatever WAITLIST says: nothing is counted, checked or sent, and it never says ok", async () => {
    vi.stubEnv("TURNSTILE_SITE_KEY", SITE_KEY);
    vi.stubEnv("WAITLIST_API_BASE", "https://api.stack19.com");
    for (const site of ["", "website"]) {
      for (const waitlist of ["", "1", "mock"]) {
        vi.stubEnv("SITE_MODE", site);
        vi.stubEnv("WAITLIST", waitlist);
        for (const talk of ["", "off", "0", "true"]) {
          vi.stubEnv("TALK_FORM", talk);
          expect(await requestTalk(form), `${site}/${waitlist}/${talk}`).toEqual({ ok: false, error: "down" });
        }
      }
    }
    expect(api).not.toHaveBeenCalled();
    expect(allow).not.toHaveBeenCalled();
  });

  it("TALK_FORM=1 without the check box's site key stays off: an unchecked form is never sent", async () => {
    vi.stubEnv("TALK_FORM", "1");
    expect(await requestTalk(form)).toEqual({ ok: false, error: "down" });
    expect(api).not.toHaveBeenCalled();
  });

  it("the live website also needs the production API's address", async () => {
    open();
    vi.stubEnv("SITE_MODE", "website");
    for (const base of ["", "https://sme-api-staging.example.com", "http://api.stack19.com"]) {
      vi.stubEnv("WAITLIST_API_BASE", base);
      expect(await requestTalk(form), base).toEqual({ ok: false, error: "down" });
    }
    expect(api).not.toHaveBeenCalled();
    vi.stubEnv("WAITLIST_API_BASE", "https://api.stack19.com");
    expect(await requestTalk(form)).toEqual({ ok: true, reference: "TQ-1A2B3C4D" });
  });

  it("mock keeps nothing: a good answer and no call to the API", async () => {
    vi.stubEnv("TALK_FORM", "mock");
    expect(await requestTalk(form)).toEqual({ ok: true });
    expect(api).not.toHaveBeenCalled();
  });
});

const posted = () => api.mock.calls.filter((c) => c[0] === "/v1/public/contact").map((c) => (c[1] as { body: Record<string, unknown> }).body);

describe('requestTalk: an API that checks the token on the form itself (`form_check: "in_form"`)', () => {
  const inForm = { "/v1/privacy/notice": () => ({ ...NOTICE, form_check: "in_form" }) };
  it("sends the token UNSPENT as the form's captcha_token and never asks the verify route", async () => {
    open();
    api.mockImplementation(answers(inForm));
    expect(await requestTalk(form)).toEqual({ ok: true, reference: "TQ-1A2B3C4D" });
    expect(paths()).toEqual(["/v1/privacy/notice", "/v1/policies/current", "/v1/public/contact"]);
    expect(posted()[0]).toMatchObject({ captcha_token: "a-token-from-the-box", consent: true, terms_version: "t1", notice_version: "p1" });
    expect(JSON.stringify(posted()[0])).not.toContain("203.0.113.9");
  });

  it("an outdated version is answered before the token is looked at, so the second try carries the same one", async () => {
    open();
    let n = 0;
    api.mockImplementation(answers({ ...inForm, "/v1/public/contact": () => { if (++n === 1) throw new ApiRequestError(409, "policy_version_outdated", "x"); return { status: "received", reference: "TQ-1A2B3C4D" }; } }));
    expect(await requestTalk(form)).toEqual({ ok: true, reference: "TQ-1A2B3C4D" });
    expect(posted().map((b) => b.captcha_token)).toEqual(["a-token-from-the-box", "a-token-from-the-box"]);
  });

  it("400 captcha_failed is 'check', never a thank-you", async () => {
    open();
    api.mockImplementation(answers({ ...inForm, "/v1/public/contact": () => { throw new ApiRequestError(400, "captcha_failed", "x"); } }));
    expect(await requestTalk(form)).toEqual({ ok: false, error: "check" });
  });

  it("a notice that cannot be read means nothing is spent and nothing is sent", async () => {
    open();
    api.mockImplementation(answers({ "/v1/privacy/notice": () => { throw new ApiRequestError(503, "api_unreachable", "x"); } }));
    expect(await requestTalk(form)).toEqual({ ok: false, error: "down" });
    expect(paths()).toEqual(["/v1/privacy/notice"]);
  });
});

describe("requestTalk: an older API (no form_check): the token is spent at the verify route", () => {
  it("asks the check first, with the visitor's address, then sends the form with captcha_token null (the token is single use)", async () => {
    open();
    expect(await requestTalk(form)).toEqual({ ok: true, reference: "TQ-1A2B3C4D" });
    expect(paths()).toEqual(["/v1/privacy/notice", "/v1/public/turnstile/verify", "/v1/policies/current", "/v1/public/contact"]);
    expect(api.mock.calls[1][1]).toEqual({ method: "POST", body: { token: "a-token-from-the-box", ip: "203.0.113.9" } });
    expect(posted()[0]).toMatchObject({ captcha_token: null, consent: true, terms_version: "t1", notice_version: "p1" });
    expect(JSON.stringify(posted()[0])).not.toContain("a-token-from-the-box");
  });

  it("a bad token, an unusable answer or a check that cannot be reached all mean 'check', and the form is not sent", async () => {
    open();
    const refusals: (() => unknown)[] = [() => ({ ok: false }), () => ({ ok: "true" }), () => null, () => { throw new ApiRequestError(503, "api_unreachable", "x"); }];
    for (const verify of refusals) {
      api.mockClear();
      api.mockImplementation(answers({ "/v1/public/turnstile/verify": verify }));
      expect(await requestTalk(form)).toEqual({ ok: false, error: "check" });
      expect(paths()).toEqual(["/v1/privacy/notice", "/v1/public/turnstile/verify"]);
    }
  });

  it("no token, or a thing that is not one, is refused before the API is asked at all", async () => {
    open();
    for (const turnstileToken of [undefined, null, "", "short", 12345678901, "x".repeat(2049)]) {
      expect(await requestTalk({ ...form, turnstileToken })).toEqual({ ok: false, error: "check" });
    }
    expect(api).not.toHaveBeenCalled();
  });

  it("an API that checks the forms itself (not turnstile) can refuse the null token: the visitor is told the check failed, never thanked", async () => {
    open();
    api.mockImplementation(answers({ "/v1/public/contact": () => { throw new ApiRequestError(400, "captcha_failed", "x"); } }));
    expect(await requestTalk(form)).toEqual({ ok: false, error: "check" });
  });

  it("the form switched off at the API (404) is not a thank-you", async () => {
    open();
    api.mockImplementation(answers({ "/v1/public/contact": () => { throw new ApiRequestError(404, "not_found", "x"); } }));
    expect(await requestTalk(form)).toEqual({ ok: false, error: "down" });
  });
});

describe("requestTalk: before anything is sent", () => {
  it("checks every field first, and the hidden field is a quiet success that sends nothing", async () => {
    open();
    expect(await requestTalk({ ...form, consent: false })).toEqual({ ok: false, error: "consent" });
    expect(await requestTalk({ ...form, name: "" })).toEqual({ ok: false, error: "name" });
    expect(await requestTalk({ ...form, website: "https://spam.example" })).toEqual({ ok: true });
    expect(api).not.toHaveBeenCalled();
    expect(allow).not.toHaveBeenCalled();
  });

  it("an address that tried too often is told to wait", async () => {
    open();
    allow.mockReturnValue(false);
    expect(await requestTalk(form)).toEqual({ ok: false, error: "rate" });
    expect(allow).toHaveBeenCalledWith("203.0.113.9");
    expect(api).not.toHaveBeenCalled();
  });
});
