import { describe, expect, it, vi } from "vitest";

import { buildCsp } from "./csp";
import { formProof, hasFormToken, passesTurnstile, turnstileSiteKey } from "./turnstile";

const ON = "0x4AAA-site";

describe("Turnstile on the public forms", () => {
  it("is on when the (public) site key is set; the web holds no secret", () => {
    expect(turnstileSiteKey(undefined)).toBeNull();
    expect(turnstileSiteKey(" ")).toBeNull();
    expect(turnstileSiteKey(ON)).toBe("0x4AAA-site");
  });
  it("lets every form through when it is off (nobody is asked anything)", async () => {
    const verify = vi.fn(async () => false);
    expect(await passesTurnstile(undefined, null, undefined, verify)).toBe(true);
    expect(verify).not.toHaveBeenCalled();
  });
  it("hands a token of the right shape and the address to the check, and passes only what it passes", async () => {
    const verify = vi.fn(async () => true);
    expect(await passesTurnstile("a-good-token-123", "203.0.113.7", ON, verify)).toBe(true);
    expect(verify).toHaveBeenCalledWith("a-good-token-123", "203.0.113.7");
    expect(await passesTurnstile("a-used-token-123", null, ON, async () => false)).toBe(false);
  });
  it("fails closed: no token, a token of the wrong shape, all mean 'not checked' without asking", async () => {
    const verify = vi.fn(async () => true);
    for (const t of [undefined, null, "", "short", 5, "x".repeat(3000)]) expect(await passesTurnstile(t, null, ON, verify)).toBe(false);
    expect(verify).not.toHaveBeenCalled();
  });
  it("a form's token goes to ONE place: unspent with the form when the API checks it there, else spent here and the form carries null", async () => {
    const verify = vi.fn(async () => true);
    expect(await formProof("a-good-token-123", "203.0.113.7", true, ON, verify)).toEqual({ captchaToken: "a-good-token-123" });
    expect(verify).not.toHaveBeenCalled();
    expect(await formProof("a-good-token-123", "203.0.113.7", false, ON, verify)).toEqual({ captchaToken: null });
    expect(verify).toHaveBeenCalledWith("a-good-token-123", "203.0.113.7");
    expect(await formProof("a-used-token-123", null, false, ON, async () => false)).toBeNull();
    for (const inForm of [true, false]) for (const t of [undefined, "short", 5, "x".repeat(3000)]) expect(await formProof(t, null, inForm, ON, verify)).toBeNull();
    expect(await formProof("a-good-token-123", null, true, undefined, verify)).toEqual({ captchaToken: null }); // the web's check off
    expect(verify).toHaveBeenCalledTimes(1);
    expect(hasFormToken("a-good-token-123", ON)).toBe(true);
    expect(hasFormToken("short", ON)).toBe(false);
    expect(hasFormToken(undefined, undefined)).toBe(true);
  });
  it("the page policy allows Cloudflare's frame only when the check is on", () => {
    expect(buildCsp("n", false)).not.toContain("challenges.cloudflare.com");
    expect(buildCsp("n", false, null, true)).toContain("frame-src https://challenges.cloudflare.com");
    expect(buildCsp("n", false, null, true)).toContain("frame-ancestors 'none'");
    expect(buildCsp("n", false, null, true)).toContain("'strict-dynamic'");
  });
});

describe("Cashfree's checkout addresses (CASHFREE_CHECKOUT)", () => {
  it("are in the page rules only while the switch is on, and only for Cashfree's checkout", () => {
    expect(buildCsp("n", false)).not.toContain("cashfree.com");
    expect(buildCsp("n", false)).toContain("form-action 'self';");
    const prod = buildCsp("n", false, null, false, null, false, false, "production");
    expect(prod).toContain("frame-src https://sdk.cashfree.com https://api.cashfree.com https://payments.cashfree.com");
    expect(prod).toContain("connect-src 'self' https://api.cashfree.com https://payments.cashfree.com");
    expect(prod).toContain("form-action 'self' https://api.cashfree.com https://payments.cashfree.com");
    expect(prod).not.toContain("sandbox.cashfree.com");
    const sandbox = buildCsp("n", false, null, false, null, false, false, "sandbox");
    expect(sandbox).toContain("frame-src https://sdk.cashfree.com https://sandbox.cashfree.com https://payments-test.cashfree.com");
    expect(sandbox).toContain("form-action 'self' https://sandbox.cashfree.com https://payments-test.cashfree.com");
    expect(sandbox).not.toContain("api.cashfree.com");
    expect(sandbox).toContain("frame-ancestors 'none'");
    expect(sandbox).not.toContain("razorpay");
  });
});
