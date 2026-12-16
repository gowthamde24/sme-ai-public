import { describe, expect, it, vi } from "vitest";

import { createSignupLimiter } from "@/lib/auth/signup-limit";
import { TERMS_VERSION } from "@/lib/auth/terms";

import { runSignUp, type SignUpAuth } from "./signup-logic";

const GOOD = {
  name: "Asha Rao",
  email: "Asha@Example.test",
  password: "a long enough passphrase",
  businessName: "Sri Lakshmi Silks",
  acceptTerms: true,
};

function deps(over: Partial<{ signUp: SignUpAuth["signUp"]; allow: boolean }> = {}) {
  const signUp = vi.fn(over.signUp ?? (async () => ({ data: { user: { identities: [{}] } }, error: null })));
  const limiter = { allow: vi.fn(() => over.allow ?? true) };
  return { signUp, limiter, d: { auth: { signUp } as SignUpAuth, limiter, ip: "203.0.113.7", minMilliseconds: 0 } };
}

describe("runSignUp", () => {
  it("signs up with the lower-cased address and sends the terms version, name and business name as metadata (never the password anywhere else)", async () => {
    const { signUp, d } = deps();
    expect(await runSignUp(GOOD, d)).toEqual({ ok: true, next: "check-email" });
    expect(signUp).toHaveBeenCalledOnce();
    expect(signUp).toHaveBeenCalledWith({
      email: "asha@example.test",
      password: GOOD.password,
      options: { data: { display_name: "Asha Rao", business_name: "Sri Lakshmi Silks", terms_version: TERMS_VERSION } },
    });
    expect(TERMS_VERSION).toBe("2026-12-14");
    expect(TERMS_VERSION).toMatch(/^[a-z0-9][a-z0-9.-]{0,29}$/); // the database's own check (public.terms_acceptances)
  });

  it.each([
    ["no name", { name: " " }],
    ["a name over 100 characters", { name: "x".repeat(101) }],
    ["no email", { email: "" }],
    ["a bad email", { email: "no-at-sign" }],
    ["an email over 254 characters", { email: `${"a".repeat(250)}@b.test` }],
    ["no business name", { businessName: "  " }],
    ["a business name over 120 characters", { businessName: "x".repeat(121) }],
  ])("%s is invalid and never reaches the Auth server or the brake", async (_label, over) => {
    const { signUp, limiter, d } = deps();
    expect(await runSignUp({ ...GOOD, ...over }, d)).toEqual({ ok: false, error: "invalid" });
    expect(signUp).not.toHaveBeenCalled();
    expect(limiter.allow).not.toHaveBeenCalled();
  });

  it.each([null, undefined, "x", 5, [], {}])("a body that is %j is invalid", async (body) => {
    const { signUp, d } = deps();
    expect(await runSignUp(body, d)).toEqual({ ok: false, error: "invalid" });
    expect(signUp).not.toHaveBeenCalled();
  });

  it.each([false, undefined, "true", 1, null])("terms %j are not accepted", async (acceptTerms) => {
    const { signUp, d } = deps();
    expect(await runSignUp({ ...GOOD, acceptTerms }, d)).toEqual({ ok: false, error: "terms_required" });
    expect(signUp).not.toHaveBeenCalled();
  });

  it.each(["short", "password1234", "a".repeat(73), "asha@example.test!!", "aaaaaaaaaaaaaaaa", 12345678901234, undefined])(
    "the password %j is weak",
    async (password) => {
      const { signUp, d } = deps();
      expect(await runSignUp({ ...GOOD, password }, d)).toEqual({ ok: false, error: "weak_password" });
      expect(signUp).not.toHaveBeenCalled();
    },
  );

  it("refuses with too_many_signups when the address is at its limit, before the Auth server is asked", async () => {
    const { signUp, limiter, d } = deps({ allow: false });
    expect(await runSignUp(GOOD, d)).toEqual({ ok: false, error: "too_many_signups" });
    expect(limiter.allow).toHaveBeenCalledWith("203.0.113.7");
    expect(signUp).not.toHaveBeenCalled();
  });

  it("holds the real brake to N per hour per address", async () => {
    // (minMilliseconds: 0 like every other test here: the 800 ms answer padding is tested on its own; with it this test took 4.8 s)
    const real = createSignupLimiter({ maxPerHour: 5, now: () => 1 });
    const { signUp } = deps();
    const results = [];
    for (let i = 0; i < 7; i += 1) {
      results.push(await runSignUp({ ...GOOD, email: `p${i}@example.test` }, { auth: { signUp } as SignUpAuth, limiter: real, ip: "198.51.100.9", minMilliseconds: 0 }));
    }
    expect(results.filter((r) => r.ok)).toHaveLength(5);
    expect(results.slice(5)).toEqual([{ ok: false, error: "too_many_signups" }, { ok: false, error: "too_many_signups" }]);
    // a different address is not held back
    expect(await runSignUp(GOOD, { auth: { signUp } as SignUpAuth, limiter: real, ip: "198.51.100.10", minMilliseconds: 0 })).toEqual({ ok: true, next: "check-email" });
  });

  it.each([
    [{ code: "weak_password", status: 422 }, "weak_password"],
    [{ code: "over_email_send_rate_limit", status: 429 }, "too_many_signups"],
    [{ code: "over_request_rate_limit", status: 429 }, "too_many_signups"],
    [{ status: 429 }, "too_many_signups"],
    [{ code: "signup_disabled", status: 422 }, "closed"], // the Auth server takes no new accounts: "not open", not "check your details" (14 Dec 2026)
    [{ code: "unexpected_failure", status: 500 }, "invalid"],
    [{}, "invalid"],
  ])("maps the Auth error %j to %s", async (error, want) => {
    const { d } = deps({ signUp: async () => ({ data: null, error }) });
    expect(await runSignUp(GOOD, d)).toEqual({ ok: false, error: want });
  });

  describe("no account enumeration (ADR 0003): an address that already has an account is answered exactly like a new one", () => {
    const NEW = async () => ({ data: { user: { identities: [{}] } }, error: null });
    const SAME = { ok: true, next: "check-email" };

    it.each([
      ["this stack: 'already registered' (user_already_exists)", async () => ({ data: null, error: { code: "user_already_exists", status: 422 } })],
      ["the other code for it (email_exists)", async () => ({ data: null, error: { code: "email_exists", status: 422 } })],
      ["a hosted project that hides it: a user with no identities", async () => ({ data: { user: { identities: [] } }, error: null })],
    ])("%s answers check-email, byte for byte the same as a new address", async (_label, existing) => {
      const a = await runSignUp(GOOD, deps({ signUp: NEW }).d);
      const b = await runSignUp(GOOD, deps({ signUp: existing }).d);
      expect(b).toEqual(SAME);
      expect(JSON.stringify(b)).toBe(JSON.stringify(a));
    });

    it("never says 'taken', 'exists' or 'registered' in any answer", async () => {
      const out = JSON.stringify(await runSignUp(GOOD, deps({ signUp: async () => ({ data: null, error: { code: "user_already_exists" } }) }).d));
      expect(out).not.toMatch(/taken|exist|regist/i);
    });

    it("holds both answers to the same minimum duration, so speed does not tell them apart", async () => {
      const timed = async (signUp: SignUpAuth["signUp"]) => {
        const started = Date.now();
        await runSignUp(GOOD, { ...deps({ signUp }).d, minMilliseconds: 120 });
        return Date.now() - started;
      };
      const fresh = await timed(NEW);
      const known = await timed(async () => ({ data: null, error: { code: "user_already_exists" } }));
      expect(fresh).toBeGreaterThanOrEqual(110);
      expect(known).toBeGreaterThanOrEqual(110);
      expect(Math.abs(fresh - known)).toBeLessThan(80);
    });

    it("a failure that is not 'already registered' is still reported as before", async () => {
      expect(await runSignUp(GOOD, deps({ signUp: async () => ({ data: null, error: { code: "weak_password" } }) }).d)).toEqual({ ok: false, error: "weak_password" });
    });
  });

  it("a thrown network error is 'invalid', never a crash, and says nothing about the cause", async () => {
    const { d } = deps({ signUp: async () => { throw new Error("ECONNREFUSED 10.1.2.3"); } });
    expect(await runSignUp(GOOD, d)).toEqual({ ok: false, error: "invalid" });
  });

  it("never puts the password or the address in what it returns", async () => {
    const { d } = deps({ signUp: async () => ({ data: null, error: { code: "weak_password" } }) });
    const out = JSON.stringify(await runSignUp(GOOD, d));
    expect(out).not.toContain(GOOD.password);
    expect(out.toLowerCase()).not.toContain("example.test");
  });
});

describe("the Terms and Privacy Policy versions the page showed (job CF)", () => {
  it("are kept with the account as metadata, so the first-login setup can record them", async () => {
    const { signUp, d } = deps();
    await runSignUp({ ...GOOD, policyVersions: { terms: "2026-11-01", privacy: "2026-10-01" } }, d);
    expect(signUp).toHaveBeenCalledWith(expect.objectContaining({ options: { data: { display_name: "Asha Rao", business_name: "Sri Lakshmi Silks", terms_version: TERMS_VERSION, accepted_terms_version: "2026-11-01", accepted_privacy_version: "2026-10-01" } } }));
  });
  it.each([
    ["none", undefined],
    ["a version that is not well formed", { terms: "<script>", privacy: "2026-10-01" }],
    ["only one of the two", { terms: "2026-11-01" }],
    ["a number", { terms: 5, privacy: 6 }],
    ["a version over 32 characters", { terms: "x".repeat(33), privacy: "2026-10-01" }],
  ])("%s: nothing is kept (the person is asked on the accept page instead), and the sign-up still works", async (_n, policyVersions) => {
    const { signUp, d } = deps();
    expect(await runSignUp({ ...GOOD, policyVersions }, d)).toEqual({ ok: true, next: "check-email" });
    expect(Object.keys((signUp.mock.calls[0][0] as { options: { data: object } }).options.data).sort()).toEqual(["business_name", "display_name", "terms_version"]);
  });
  it("are not asked for when the box is not ticked", async () => {
    const { signUp, d } = deps();
    expect(await runSignUp({ ...GOOD, acceptTerms: false, policyVersions: { terms: "a", privacy: "b" } }, d)).toEqual({ ok: false, error: "terms_required" });
    expect(signUp).not.toHaveBeenCalled();
  });
  it("an Auth server that takes no new accounts says sign-up is not open, never 'check your details' (sign-up walk, 14 Dec 2026)", async () => {
    for (const code of ["signup_disabled", "email_provider_disabled"]) {
      const { d } = deps({ signUp: async () => ({ data: null, error: { code, status: 422, message: "x" } }) as never });
      expect(await runSignUp(GOOD, d), code).toEqual({ ok: false, error: "closed" });
    }
  });

  it("never passes the form's captcha token to Supabase (15 Dec 2026: we check it ourselves), and a captcha refusal from Supabase is still 'check'", async () => {
    const { signUp, d } = deps({ signUp: async () => ({ data: null, error: { code: "captcha_failed", status: 400 } }) });
    expect(await runSignUp({ ...GOOD, captchaToken: "0.token-from-widget" }, d)).toEqual({ ok: false, error: "check" });
    expect(signUp.mock.calls[0][0].options).not.toHaveProperty("captchaToken");
    const plain = deps();
    await runSignUp(GOOD, plain.d);
    expect(plain.signUp.mock.calls[0][0].options).not.toHaveProperty("captchaToken");
  });
});

describe("the sign-up ticket (SIGNUP_TICKET; C1's 'before user created' hook, e-mail only)", () => {
  it("puts the ticket in the account's metadata as signup_ticket and never a captcha token", async () => {
    const { signUp, d } = deps();
    await runSignUp({ ...GOOD, signupTicket: "tkt_0123456789abcdef", captchaToken: "0.ignored-token" }, d);
    const call = (signUp as unknown as { mock: { calls: unknown[][] } }).mock.calls[0][0] as { options: Record<string, unknown> & { data: Record<string, string> } };
    expect(call.options.data.signup_ticket).toBe("tkt_0123456789abcdef");
    expect(call.options).not.toHaveProperty("captchaToken");
  });
  it("a hook refusal (no ticket, used or another address, expired) is the calm 'check' answer", async () => {
    for (const message of ["signup_ticket_required", "signup_ticket_invalid", "signup_ticket_expired"]) {
      const { d } = deps({ signUp: (async () => ({ data: { user: null, session: null }, error: { status: 400, code: "unexpected_failure", message } })) as unknown as SignUpAuth["signUp"] });
      expect(await runSignUp(GOOD, d), message).toEqual({ ok: false, error: "check" });
    }
  });
});
