import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "./client";

const apiPublicRequest = vi.fn();
vi.mock("./client", async (importOriginal) => ({ ...(await importOriginal<typeof import("./client")>()), apiPublicRequest: (...a: unknown[]) => apiPublicRequest(...a) }));

import { postWaitlist, waitlistBody } from "./waitlist";

const value = { name: "Lakshmi", businessType: "education" as const, city: "Guntur", phone: "+919876543210", email: null, language: "ml" as const, marketingOptIn: false };
const NOBODY = { token: null, ip: null };
beforeEach(() => {
  vi.resetAllMocks();
  vi.stubEnv("TURNSTILE_SITE_KEY", "");
});
afterEach(() => vi.unstubAllEnvs());

describe("the public waitlist call (contract-dpdp.md, section 1)", () => {
  it("the ad tick's field (docs/contracts/ad-measurement.md): sent only when the notice says ad_measurement 'meta' AND the visitor ticked; fbc and fbp only when there", async () => {
    const ad = { event_id: "7c0e2f6a-1111", page_url: "https://stack19.com/", user_agent: "UA", fbc: null, fbp: "fb.1.1733900000000.42" };
    apiPublicRequest.mockResolvedValueOnce({ privacy_version: "2026-12-11", ad_measurement: "meta" }).mockResolvedValueOnce({ status: "joined" });
    await postWaitlist(value, { ...NOBODY, ad });
    expect(apiPublicRequest.mock.calls.at(-1)?.[1].body.ad_measurement).toEqual({ consent: true, event_id: "7c0e2f6a-1111", page_url: "https://stack19.com/", user_agent: "UA", fbp: "fb.1.1733900000000.42" });
    apiPublicRequest.mockResolvedValueOnce({ privacy_version: "2026-12-11" }).mockResolvedValueOnce({ status: "joined" });
    await postWaitlist(value, { ...NOBODY, ad });
    expect(apiPublicRequest.mock.calls.at(-1)?.[1].body).not.toHaveProperty("ad_measurement"); // the running API cannot send it now
    apiPublicRequest.mockResolvedValueOnce({ privacy_version: "2026-12-11", ad_measurement: "meta" }).mockResolvedValueOnce({ status: "joined" });
    await postWaitlist(value, NOBODY);
    expect(apiPublicRequest.mock.calls.at(-1)?.[1].body).not.toHaveProperty("ad_measurement"); // not ticked
  });

  it("sends the contract's fields with the notice version the visitor saw, marketing as given, and no captcha token yet", () => {
    expect(waitlistBody(value, "2026-10-25")).toEqual({ name: "Lakshmi", business_type: "education", city: "Guntur", phone: "+919876543210", email: null, language: "ml", marketing_opt_in: false, notice_version: "2026-10-25", captcha_token: null });
  });

  it("reads the notice, then posts without a sign-in; 'joined' and 'already_joined' are the same thank-you", async () => {
    apiPublicRequest.mockResolvedValueOnce({ privacy_version: "2026-10-25" }).mockResolvedValueOnce({ status: "joined", marketing_opt_in: false });
    expect(await postWaitlist(value, NOBODY)).toEqual({ ok: true, fresh: true });
    expect(apiPublicRequest).toHaveBeenNthCalledWith(1, "/v1/privacy/notice");
    expect(apiPublicRequest).toHaveBeenNthCalledWith(2, "/v1/public/waitlist", { method: "POST", body: expect.objectContaining({ notice_version: "2026-10-25", marketing_opt_in: false }) });
    apiPublicRequest.mockResolvedValueOnce({ privacy_version: "2026-10-25" }).mockResolvedValueOnce({ status: "already_joined" });
    expect(await postWaitlist(value, NOBODY)).toEqual({ ok: true, fresh: false }); // the same thank-you, but not a new entry (no ad event)
  });

  it("a rate limit is 'rate'; a refusal of the form is 'invalid'; anything else (API down, a strange answer) is 'down', never a success", async () => {
    apiPublicRequest.mockResolvedValue({ privacy_version: "v1" });
    apiPublicRequest.mockResolvedValueOnce({ privacy_version: "v1" }).mockRejectedValueOnce(new ApiRequestError(429, "rate_limited", "x", undefined, undefined, 60));
    expect(await postWaitlist(value, NOBODY)).toEqual({ ok: false, error: "rate" });
    apiPublicRequest.mockResolvedValueOnce({ privacy_version: "v1" }).mockRejectedValueOnce(new ApiRequestError(422, "invalid", "x"));
    expect(await postWaitlist(value, NOBODY)).toEqual({ ok: false, error: "invalid" });
    apiPublicRequest.mockResolvedValueOnce({ privacy_version: "v1" }).mockRejectedValueOnce(new ApiRequestError(503, "api_unreachable", "x"));
    expect(await postWaitlist(value, NOBODY)).toEqual({ ok: false, error: "down" });
    apiPublicRequest.mockResolvedValueOnce({ privacy_version: "v1" }).mockResolvedValueOnce({ status: "weird" });
    expect(await postWaitlist(value, NOBODY)).toEqual({ ok: false, error: "down" });
    apiPublicRequest.mockRejectedValueOnce(new ApiRequestError(500, "http_error", "x"));
    expect(await postWaitlist(value, NOBODY)).toEqual({ ok: false, error: "down" }); // the notice itself could not be read
    apiPublicRequest.mockResolvedValueOnce({ privacy_version: "../../etc" });
    expect(await postWaitlist(value, NOBODY)).toEqual({ ok: false, error: "down" }); // a notice version that is not a version is not passed on
  });
});

describe("where the check box's token goes (`form_check`, contract-dpdp.md): one token, one place", () => {
  const VISITOR = { token: "a-token-from-the-box", ip: "203.0.113.9" };
  const calls = () => apiPublicRequest.mock.calls.map((c) => c[0] as string);
  const sent = () => (apiPublicRequest.mock.calls.find((c) => c[0] === "/v1/public/waitlist")![1] as { body: Record<string, unknown> }).body;
  const api = (notice: Record<string, unknown>, over: Record<string, () => unknown> = {}) =>
    apiPublicRequest.mockImplementation((path: string) => Promise.resolve().then(() => ({ "/v1/privacy/notice": () => notice, "/v1/public/turnstile/verify": () => ({ ok: true }), "/v1/public/waitlist": () => ({ status: "joined" }), ...over })[path]!()));
  beforeEach(() => vi.stubEnv("TURNSTILE_SITE_KEY", "1x00000000000000000000AA"));

  it('"in_form": the token goes UNSPENT with the form; the verify route is not asked', async () => {
    api({ privacy_version: "v1", form_check: "in_form" });
    expect(await postWaitlist(value, VISITOR)).toMatchObject({ ok: true });
    expect(calls()).toEqual(["/v1/privacy/notice", "/v1/public/waitlist"]);
    expect(sent()).toMatchObject({ captcha_token: "a-token-from-the-box" });
    expect(JSON.stringify(sent())).not.toContain("203.0.113.9"); // no visitor address goes with a form
  });

  it('an older API (no form_check), "none" or a word we do not know: spent at the verify route first, and the form carries null', async () => {
    for (const form_check of [undefined, "none", "elsewhere", true]) {
      apiPublicRequest.mockReset();
      api({ privacy_version: "v1", ...(form_check === undefined ? {} : { form_check }) });
      expect(await postWaitlist(value, VISITOR), String(form_check)).toMatchObject({ ok: true });
      expect(calls()).toEqual(["/v1/privacy/notice", "/v1/public/turnstile/verify", "/v1/public/waitlist"]);
      expect(apiPublicRequest.mock.calls[1][1]).toEqual({ method: "POST", body: { token: "a-token-from-the-box", ip: "203.0.113.9" } });
      expect(sent()).toMatchObject({ captcha_token: null });
    }
  });

  it("the older way refused: 'check', and the form is not sent", async () => {
    api({ privacy_version: "v1" }, { "/v1/public/turnstile/verify": () => ({ ok: false }) });
    expect(await postWaitlist(value, VISITOR)).toEqual({ ok: false, error: "check" });
    expect(calls()).toEqual(["/v1/privacy/notice", "/v1/public/turnstile/verify"]);
  });

  it("the check on and no usable token: nothing is posted, whichever API it is", async () => {
    for (const form_check of ["in_form", undefined]) {
      apiPublicRequest.mockReset();
      api({ privacy_version: "v1", ...(form_check ? { form_check } : {}) });
      expect(await postWaitlist(value, { token: "short", ip: null })).toEqual({ ok: false, error: "check" });
      expect(calls()).toEqual(["/v1/privacy/notice"]);
    }
  });

  it("the API's 400 captcha_failed is 'check', never 'down' and never a thank-you", async () => {
    api({ privacy_version: "v1", form_check: "in_form" }, { "/v1/public/waitlist": () => { throw new ApiRequestError(400, "captcha_failed", "x"); } });
    expect(await postWaitlist(value, VISITOR)).toEqual({ ok: false, error: "check" });
  });

  it("the web's check off but the API's on: the form goes with null and the API's refusal is shown (closed, never unchecked)", async () => {
    vi.stubEnv("TURNSTILE_SITE_KEY", "");
    api({ privacy_version: "v1", form_check: "in_form" }, { "/v1/public/waitlist": () => { throw new ApiRequestError(400, "captcha_failed", "x"); } });
    expect(await postWaitlist(value, VISITOR)).toEqual({ ok: false, error: "check" });
    expect(calls()).toEqual(["/v1/privacy/notice", "/v1/public/waitlist"]);
    expect(sent()).toMatchObject({ captcha_token: null });
  });
});
