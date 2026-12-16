import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const apiRequest = vi.fn();
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { ApiRequestError } from "@/lib/api/client";
import { CLAIM_REASONS, claimReasonKey } from "@/lib/api/signup-open";
import { PLAN_FACTS } from "@/lib/site/plans";

import { freeStartRefusal } from "./free-start-said";
import { FREE_START_PAISE } from "./mock-state";
import { MOCK_PRICING } from "./pricing";
import { claimFreeStart } from "./source";

const T = "11111111-2222-4333-8444-555555555555";

beforeEach(() => {
  apiRequest.mockReset();
  vi.stubEnv("BALANCE_SCREENS", "1");
  vi.stubEnv("EARLY_ACCESS", "");
});
afterEach(() => vi.unstubAllEnvs());

describe("“Claim your free start” (C1's #1528: POST /billing/free-start answers 200 {granted, reason, balance_paise})", () => {
  it("granted (or an older API's answer without `granted`) is done; granted:false is a refusal with its word", async () => {
    apiRequest.mockResolvedValueOnce({ granted: true, reason: null, balance_paise: 3000, balance_text: "₹30" });
    expect(await claimFreeStart("tok", T)).toEqual({ ok: true });
    expect(apiRequest).toHaveBeenCalledWith(`/v1/tenants/${T}/billing/free-start`, "tok", { method: "POST", body: "{}" });
    apiRequest.mockResolvedValueOnce({ balance_paise: 5000 });
    expect(await claimFreeStart("tok", T)).toEqual({ ok: true });
    apiRequest.mockResolvedValueOnce({ granted: false, reason: "daily_cap", balance_paise: 0, balance_text: "₹0" });
    expect(await claimFreeStart("tok", T)).toEqual({ ok: false, error: "refused", reason: "daily_cap" });
    apiRequest.mockResolvedValueOnce({ granted: false, reason: 7 });
    expect(await claimFreeStart("tok", T)).toEqual({ ok: false, error: "refused", reason: null });
    apiRequest.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    expect(await claimFreeStart("tok", T)).toEqual({ ok: false, error: "not_available" });
  });
});

describe("one plain sentence per refusal, never the word", () => {
  it("every reason of the contract has its own sentence in all four languages; an unknown word is the calm generic one", () => {
    expect([...CLAIM_REASONS].sort()).toEqual(["already_granted", "closed", "consent_missing", "daily_cap", "email_blocked", "email_unconfirmed", "email_used", "phone_not_verified", "phone_used", "rate"]);
    for (const lang of ["en", "te", "hi", "kn"] as const) {
      const said = new Set<string>();
      for (const r of CLAIM_REASONS) {
        const text = freeStartRefusal(lang, r);
        expect(claimReasonKey(r)).toBe(`su.claim.${r}`);
        expect(text, `${lang} ${r}`).not.toMatch(/su\.claim|_/);
        expect(text.length, `${lang} ${r}`).toBeGreaterThan(10);
        said.add(text);
      }
      expect(said.size, lang).toBe(CLAIM_REASONS.length); // each reason says something different
    }
    expect(freeStartRefusal("en", "daily_cap")).toBe("Today's free starts are used up. Try again tomorrow, or add credits.");
    expect(freeStartRefusal("en", "email_used")).toBe("This e-mail address already had its free start.");
    expect(freeStartRefusal("en", "rate")).toBe("Too many tries just now. Try again in a little while.");
    expect(freeStartRefusal("en", "email_unconfirmed")).toBe("Confirm your e-mail first.");
    expect(freeStartRefusal("en", "closed")).toBe("Free starts are not open right now.");
    for (const odd of [null, "", "made_up", "constructor"]) expect(freeStartRefusal("en", odd)).toBe("Could not do that. Try again in a minute.");
  });
});

describe("the launch offer: ₹30 with an e-mail, no phone-checked amount promised (owner, 16 Dec 2026)", () => {
  it("the test state and the fixture catalogue say ₹30, as the public site's facts do", () => {
    expect(FREE_START_PAISE).toBe(PLAN_FACTS.trialEmail * 100);
    expect(MOCK_PRICING.freeStartText).toBe(`₹${PLAN_FACTS.trialEmail} free to start, no card`);
    expect("trialPhone" in PLAN_FACTS).toBe(false);
  });
});
