import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const submitAccountSetup = vi.fn();
const revalidatePath = vi.fn();
vi.mock("next/cache", () => ({ revalidatePath: (...a: unknown[]) => revalidatePath(...a) }));
const user = vi.fn();
const currentPolicies = vi.fn();
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => user() }));
vi.mock("@/lib/api/policy", async (orig) => ({ ...(await orig<typeof import("@/lib/api/policy")>()), getCurrentPolicies: () => currentPolicies() }));
vi.mock("@/lib/api/account", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/account")>()),
  submitAccountSetup: (...a: unknown[]) => submitAccountSetup(...a),
  fetchAccountSetup: (...a: unknown[]) => fetchSetup(...a),
}));

const signupState = vi.fn();
const claim = vi.fn();
const status = vi.fn();
vi.mock("@/lib/api/signup-open", async (orig) => ({ ...(await orig<typeof import("@/lib/api/signup-open")>()), readSignupState: () => signupState(), getSignupStatus: async () => status(), claimTrial: (...a: unknown[]) => claim(...a) }));
const fetchSetup = vi.fn();

import { completeSetup } from "./actions";

describe("the completeSetup action", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    user.mockReturnValue({ id: "u", accessToken: "token-9" });
    currentPolicies.mockResolvedValue({ terms: "2026-11-01", privacy: "2026-10-01" });
    signupState.mockResolvedValue({ kind: "closed" });
    status.mockResolvedValue(null);
  });

  const STATUS = { open: true, consentDone: false, phoneVerified: false };
  it.each([
    ["sign-up is open and the three texts are not agreed", { kind: "status", status: STATUS }],
    ["the sign-up status cannot be read", { kind: "unreadable" }],
  ])("makes no business when %s, even when it is called without the step (1 Dec 2026): the page is to be drawn again", async (_n, state) => {
    signupState.mockResolvedValue(state);
    expect(await completeSetup({ businessType: "textiles", language: "en" })).toEqual({ ok: false, error: "", reload: true });
    expect(submitAccountSetup).not.toHaveBeenCalled();
    expect(revalidatePath).not.toHaveBeenCalled();
  });
  it.each([
    ["sign-up is closed (the API says so)", { kind: "closed" }],
    ["the switch for new sign-ups is off", { kind: "status", status: { ...STATUS, open: false } }],
    ["the three texts are agreed (the phone check only gates the free credit)", { kind: "status", status: { ...STATUS, consentDone: true } }],
  ])("makes the business when %s", async (_n, state) => {
    signupState.mockResolvedValue(state);
    submitAccountSetup.mockResolvedValue({ tenantId: "t", created: true });
    expect(await completeSetup({ businessType: "textiles", language: "en" })).toEqual({ ok: true });
  });

  it("uses the signed-in person's own token and refreshes /app on success", async () => {
    submitAccountSetup.mockResolvedValue({ tenantId: "t", created: true });
    expect(await completeSetup({ businessType: "textiles", language: "hi" })).toEqual({ ok: true });
    expect(submitAccountSetup).toHaveBeenCalledWith("token-9", { businessType: "textiles", language: "hi", acceptedTerms: "2026-11-01", acceptedPrivacy: "2026-10-01" });
    expect(revalidatePath).toHaveBeenCalledWith("/app");
  });

  it("an account made by e-mail sends the versions it accepted on the sign-up page, not today's", async () => {
    user.mockReturnValue({ id: "u", accessToken: "token-9", signupPolicies: { terms: "2026-09-01", privacy: "2026-09-02" } });
    submitAccountSetup.mockResolvedValue({ tenantId: "t", created: true });
    await completeSetup({ businessType: "textiles", language: "en" });
    expect(submitAccountSetup).toHaveBeenCalledWith("token-9", { businessType: "textiles", language: "en", acceptedTerms: "2026-09-01", acceptedPrivacy: "2026-09-02" });
    expect(currentPolicies).not.toHaveBeenCalled();
  });

  it("an account made through Google or Facebook has no sign-up form: the setup records the versions in force, and still makes the business when they cannot be read", async () => {
    submitAccountSetup.mockResolvedValue({ tenantId: "t", created: true });
    currentPolicies.mockRejectedValue(new Error("down"));
    expect(await completeSetup({ businessType: "textiles", language: "en" })).toEqual({ ok: true });
    expect(submitAccountSetup).toHaveBeenCalledWith("token-9", { businessType: "textiles", language: "en" });
  });

  describe("the free start after the business is made (C1's #1528: the claim answers 200 {granted, reason})", () => {
    const T = "11111111-2222-4333-8444-555555555555";
    beforeEach(() => {
      signupState.mockResolvedValue({ kind: "status", status: { open: true, consentDone: true } });
      status.mockResolvedValue({ open: true, trialClaimed: false });
      fetchSetup.mockResolvedValue({ state: "done", tenantId: T });
      submitAccountSetup.mockResolvedValue({ tenantId: T, created: true });
    });
    it("granted: nothing to say, straight on", async () => {
      claim.mockResolvedValue({ granted: true, reason: null, balancePaise: 3000 });
      expect(await completeSetup({ businessType: "textiles", language: "en" })).toEqual({ ok: true });
      expect(claim).toHaveBeenCalledWith("token-9", T);
    });
    it("not granted: ONE plain sentence per reason, in the language just chosen, never the word", async () => {
      const said: Record<string, string> = {
        closed: "Free starts are not open right now.",
        email_unconfirmed: "Confirm your e-mail first.",
        email_blocked: "Free starts are not given to this kind of e-mail address. Sign up with your own e-mail.",
        phone_not_verified: "Verify your phone number first.",
        consent_missing: "Accept the terms, the privacy notice and the acceptable-use policy first.",
        email_used: "This e-mail address already had its free start.",
        daily_cap: "Today's free starts are used up. Try again tomorrow, or add credits.",
        rate: "Too many tries just now. Try again in a little while.",
        already_granted: "This business already has its free start.",
        phone_used: "This phone number already had its free start.",
      };
      for (const [reason, text] of Object.entries(said)) {
        claim.mockResolvedValueOnce({ granted: false, reason, balancePaise: 0 });
        expect(await completeSetup({ businessType: "textiles", language: "en" }), reason).toEqual({ ok: true, notice: text });
      }
      claim.mockResolvedValueOnce({ granted: false, reason: "daily_cap", balancePaise: 0 });
      expect(await completeSetup({ businessType: "textiles", language: "te" })).toEqual({ ok: true, notice: "ఈరోజు ఫ్రీ స్టార్ట్స్ అయిపోయాయి. రేపు మళ్ళీ ప్రయత్నించండి, లేదా క్రెడిట్స్ యాడ్ చేయండి." });
    });
    it("a word the web does not know, a claim that failed, or one already claimed: nothing is said and the business is still made", async () => {
      claim.mockResolvedValueOnce({ granted: false, reason: "a_new_word", balancePaise: 0 });
      expect(await completeSetup({ businessType: "textiles", language: "en" })).toEqual({ ok: true });
      claim.mockRejectedValueOnce(new Error("down"));
      expect(await completeSetup({ businessType: "textiles", language: "en" })).toEqual({ ok: true });
      status.mockResolvedValue({ open: true, trialClaimed: true });
      claim.mockClear();
      expect(await completeSetup({ businessType: "textiles", language: "en" })).toEqual({ ok: true });
      expect(claim).not.toHaveBeenCalled();
    });
  });

  it("does not refresh anything when it fails", async () => {
    expect(await completeSetup({ businessType: "Bad Type" as never, language: "en" })).toMatchObject({ ok: false });
    expect(submitAccountSetup).not.toHaveBeenCalled();
    expect(revalidatePath).not.toHaveBeenCalled();
  });
});

describe("the first sign-in records the unticked marketing box (job DQ part 2)", () => {
  const cookieJar = new Map<string, string>();
  const changeMarketing = vi.fn();
  beforeEach(async () => {
    cookieJar.clear();
    changeMarketing.mockReset();
    changeMarketing.mockResolvedValue({ ok: true, consents: {} });
    submitAccountSetup.mockResolvedValue({ tenantId: "t", created: true });
    vi.stubEnv("DPDP_SCREENS", "1");
    vi.doMock("next/headers", () => ({ cookies: async () => ({ get: (n: string) => (cookieJar.has(n) ? { value: cookieJar.get(n) } : undefined), delete: (n: string) => cookieJar.delete(n) }) }));
    vi.doMock("@/lib/dpdp/source", () => ({ changeMarketing: (...a: unknown[]) => changeMarketing(...a) }));
    vi.resetModules();
  });
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.doUnmock("next/headers");
    vi.doUnmock("@/lib/dpdp/source");
  });
  const run = async () => (await import("./actions")).completeSetup({ businessType: "textiles", language: "en" });

  it("by e-mail (the account's metadata says so): recorded once, 'signup', after the business is made", async () => {
    user.mockReturnValue({ id: "u", accessToken: "tok", signupMarketing: true });
    expect(await run()).toEqual({ ok: true });
    expect(changeMarketing).toHaveBeenCalledTimes(1);
    expect(changeMarketing).toHaveBeenCalledWith("tok", true, "signup");
  });
  it("through Google (the cookie of the browser that went there): 'google'; through Facebook: 'signup'; the cookie is used up", async () => {
    user.mockReturnValue({ id: "u", accessToken: "tok" });
    cookieJar.set("sme_signup_marketing", "google");
    await run();
    expect(changeMarketing).toHaveBeenLastCalledWith("tok", true, "google");
    expect(cookieJar.has("sme_signup_marketing")).toBe(false);
    cookieJar.set("sme_signup_marketing", "facebook");
    await run();
    expect(changeMarketing).toHaveBeenLastCalledWith("tok", true, "signup");
  });
  it("nothing is recorded when the box was not ticked, when the cookie is not ours, when the consent API is off, or when the business could not be made", async () => {
    user.mockReturnValue({ id: "u", accessToken: "tok" });
    await run();
    cookieJar.set("sme_signup_marketing", "https://evil.example");
    await run();
    expect(changeMarketing).not.toHaveBeenCalled();
    user.mockReturnValue({ id: "u", accessToken: "tok", signupMarketing: true });
    vi.stubEnv("DPDP_SCREENS", "");
    await run();
    expect(changeMarketing).not.toHaveBeenCalled();
    vi.stubEnv("DPDP_SCREENS", "1");
    submitAccountSetup.mockRejectedValue(new Error("no"));
    await run();
    expect(changeMarketing).not.toHaveBeenCalled();
  });
});
