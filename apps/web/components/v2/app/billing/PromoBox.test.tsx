// @vitest-environment node
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok" }) }));
const apiRequest = vi.fn();
vi.mock("@/lib/api/client", async (o) => ({ ...(await o<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`REDIRECT ${to}`); } }));

import { appDict } from "@/i18n/app";
import { redeemPromoAction } from "@/app/app/tenants/[tenantId]/billing/promo-actions";
import { PROMO_ANSWERS } from "@/lib/billing/promo";

import { PromoBox } from "./PromoBox";

const words = (lang: "en" | "te" | "hi" | "kn") => Object.fromEntries(Object.entries(appDict(lang) as Record<string, string>).filter(([k]) => k.startsWith("promo.")));
const T = "22222222-2222-2222-2222-222222222222";
const code = (c: string) => {
  const f = new FormData();
  f.set("code", c);
  return f;
};

describe('"Have a code?" on Billing (owner, 14 Dec 2026)', () => {
  it("is folded until clicked, a plain form, no list of codes", () => {
    const html = renderToStaticMarkup(<PromoBox words={words("en")} action={async () => undefined} answer={null} credit="" />);
    expect(html).toContain("Have a code?");
    expect(html).not.toMatch(/<details[^>]*open/);
    expect(html).toContain('name="code"');
  });
  it("says every answer in plain words, in four languages (never a raw reason)", () => {
    for (const lang of ["en", "te", "hi", "kn"] as const)
      for (const a of PROMO_ANSWERS) {
        const html = renderToStaticMarkup(<PromoBox words={words(lang)} action={async () => undefined} answer={a} credit="₹50" />);
        expect(html, `${lang} ${a}`).not.toMatch(/promo\.(ok|no)\./);
        expect(html, `${lang} ${a}`).toMatch(/<details[^>]*open/);
      }
    expect(renderToStaticMarkup(<PromoBox words={words("en")} action={async () => undefined} answer="ok" credit="₹50" />)).toContain("₹50 free credit added to your balance.");
  });
  it("the action sends the code for the business of the address and comes back with what happened", async () => {
    apiRequest.mockResolvedValueOnce({ redeemed: true, replayed: false, credit_paise: 5000, credit_text: "₹50", balance_text: "₹50", text: "x" });
    await expect(redeemPromoAction(T, code(" reel 50 "))).rejects.toThrow(`REDIRECT /app/tenants/${T}/billing?promo=ok&credit=%E2%82%B950#promo`);
    expect(apiRequest).toHaveBeenCalledWith(`/v1/tenants/${T}/billing/promo`, "tok", { method: "POST", body: JSON.stringify({ code: "REEL50" }) });
    apiRequest.mockResolvedValueOnce({ redeemed: false, reason: "expired", text: "x" });
    await expect(redeemPromoAction(T, code("FAIR2026"))).rejects.toThrow("promo=expired");
    apiRequest.mockResolvedValueOnce({ redeemed: false, reason: "something_new", text: "x" });
    await expect(redeemPromoAction(T, code("FAIR2026"))).rejects.toThrow("promo=failed");
    await expect(redeemPromoAction("not-a-uuid", code("X"))).rejects.toThrow("REDIRECT /app");
  });
});
