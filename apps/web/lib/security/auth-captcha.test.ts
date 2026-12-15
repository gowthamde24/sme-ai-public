import { describe, expect, it } from "vitest";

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
