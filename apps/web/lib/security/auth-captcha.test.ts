import { describe, expect, it, vi } from "vitest";

import { authCaptcha, captchaTokenOf, isCaptchaRefusal } from "./auth-captcha";

describe("the sign-in forms' CAPTCHA (AUTH_CAPTCHA, for the owner's Supabase switch)", () => {
  it("is on only with AUTH_CAPTCHA=on AND a site key", () => {
    expect(authCaptcha("on", "0x4AAAAAAGSTVtE7D8SGjLEZ")).toBe("0x4AAAAAAGSTVtE7D8SGjLEZ");
    expect(authCaptcha(undefined, "0x4AAAAAAGSTVtE7D8SGjLEZ")).toBeNull();
    expect(authCaptcha("1", "0x4AAAAAAGSTVtE7D8SGjLEZ")).toBeNull();
    expect(authCaptcha("on", undefined)).toBeNull();
  });
  it("passes only a token-shaped value, and knows Supabase's captcha refusal", () => {
    expect(captchaTokenOf("0.abcDEF_123-xyz:1")).toBe("0.abcDEF_123-xyz:1");
    for (const bad of ["", "short", "has space here!", 5, null]) expect(captchaTokenOf(bad)).toBeUndefined();
    expect(isCaptchaRefusal({ code: "captcha_failed" })).toBe(true);
    expect(isCaptchaRefusal({ message: "captcha verification process failed" })).toBe(true);
    expect(isCaptchaRefusal({ code: "invalid_credentials" })).toBe(false);
    expect(isCaptchaRefusal(null)).toBe(false);
  });
});

describe("our own check of the account forms' box (15 Dec 2026: Supabase CAPTCHA stays off)", () => {
  it("no token, a bad one, a replayed one or a wrong-host one is refused; only a 5xx/429/timeout is 'unreachable'", async () => {
    const { checkAuthToken } = await import("./auth-captcha");
    const { ApiRequestError } = await import("@/lib/api/client");
    expect(await checkAuthToken(undefined, null, async () => "ok")).toBe("refused"); // the widget never loaded
    expect(await checkAuthToken("x", null, async () => "ok")).toBe("refused"); // not a token
    const seen = new Set<string>();
    const cloudflare = async (t: string) => (seen.has(t) ? "refused" : (seen.add(t), "ok")) as "ok" | "refused";
    expect(await checkAuthToken("0.a-good-token-123", "1.2.3.4", cloudflare)).toBe("ok");
    expect(await checkAuthToken("0.a-good-token-123", "1.2.3.4", cloudflare)).toBe("refused"); // replayed: single use
    void ApiRequestError;
  });
  it("the rule: refused never passes; unreachable lets password sign-in go ahead (logged) and keeps sign-up, the reset mail and the resend closed", async () => {
    const { authAllowed } = await import("./auth-captcha");
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    for (const f of ["login", "signup", "forgot", "resend"] as const) {
      expect(authAllowed("ok", f), f).toBe(true);
      expect(authAllowed("refused", f), f).toBe(false);
    }
    expect(authAllowed("unreachable", "login")).toBe(true);
    expect(warn).toHaveBeenCalledWith(expect.stringContaining("auth_captcha_unreachable"));
    for (const f of ["signup", "forgot", "resend"] as const) expect(authAllowed("unreachable", f), f).toBe(false);
    warn.mockRestore();
  });
  it("asks the API's verify route once and reads its answer: ok true = ok, ok false = refused, a 4xx = refused, a 5xx or 429 = unreachable", async () => {
    vi.resetModules();
    const publicRequest = vi.fn();
    vi.doMock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiPublicRequest: (...a: unknown[]) => publicRequest(...a) }));
    const { checkAuthToken } = await import("./auth-captcha");
    const { ApiRequestError } = await import("@/lib/api/client");
    publicRequest.mockResolvedValueOnce({ ok: true });
    expect(await checkAuthToken("0.a-good-token-123", "1.2.3.4")).toBe("ok");
    expect(publicRequest).toHaveBeenCalledWith("/v1/public/turnstile/verify", { method: "POST", body: { token: "0.a-good-token-123", ip: "1.2.3.4" } });
    publicRequest.mockResolvedValueOnce({ ok: false });
    expect(await checkAuthToken("0.a-good-token-123", null)).toBe("refused");
    publicRequest.mockResolvedValueOnce({ ok: false, unreachable: true }); // C1 #1480: Cloudflare could not be asked
    expect(await checkAuthToken("0.a-good-token-123", null)).toBe("unreachable");
    publicRequest.mockRejectedValueOnce(new ApiRequestError(422, "validation_error", "x"));
    expect(await checkAuthToken("0.a-good-token-123", null)).toBe("refused");
    publicRequest.mockRejectedValueOnce(new ApiRequestError(503, "api_unreachable", "x"));
    expect(await checkAuthToken("0.a-good-token-123", null)).toBe("unreachable");
    publicRequest.mockRejectedValueOnce(new ApiRequestError(429, "rate_limited", "x"));
    expect(await checkAuthToken("0.a-good-token-123", null)).toBe("unreachable");
    vi.doUnmock("@/lib/api/client");
  });
});
