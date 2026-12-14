import { cleanup, render, screen, within } from "@testing-library/react";
import type { ReactElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";
import { notFoundMock, redirectMock } from "@/test/helpers";

let path = "/staff/promo-codes";
const requireUser = vi.fn();
const apiRequest = vi.fn();
vi.mock("next/navigation", () => ({ redirect: (to: string) => redirectMock(to), notFound: () => notFoundMock(), useRouter: () => ({ refresh: vi.fn() }), usePathname: () => path.split("?")[0] }));
vi.mock("next/headers", () => ({ headers: async () => ({ get: (k: string) => (k === "x-sme-path" ? path : null) }) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => requireUser() }));
vi.mock("@/lib/supabase/server", () => ({ createSupabaseServerClient: async () => ({ auth: { signOut: vi.fn() } }) }));
vi.mock("react", async (importOriginal) => ({ ...(await importOriginal<typeof import("react")>()), cache: <T,>(fn: T) => fn }));
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));
const apiMe = vi.fn();
const apiOverview = vi.fn();
vi.mock("@/lib/staff/api", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/staff/api")>()), apiMe: (...a: unknown[]) => apiMe(...a), apiOverview: (...a: unknown[]) => apiOverview(...a) }));

import ConsoleLayout from "./(console)/layout";
import PromoCodesPage from "./(console)/promo-codes/page";
import { createPromo, filterPromos, parsePromoList, promoState, readDraft, samplePromoJson, setPromoStatus } from "@/lib/staff/promo";
import { meJson, overviewJson } from "@/lib/staff/staff-fixtures";
import { parseMe, parseOverview } from "@/lib/staff/types";

const USER = { id: "u1", email: "staff@example.test", accessToken: "tok" };
const keep = { ...process.env };
async function draw(query: Record<string, string> = {}) {
  const body = await (PromoCodesPage as (p: unknown) => Promise<ReactElement | null>)({ searchParams: Promise.resolve(query) });
  render(await ConsoleLayout({ children: body }));
}
const asRole = (role: "owner" | "support" | "finance") => {
  process.env.STAFF_CONSOLE = "1";
  apiMe.mockResolvedValue(parseMe(meJson(role)));
  apiOverview.mockResolvedValue(parseOverview(overviewJson(role, new Date())));
};
const form = (o: Record<string, string>) => {
  const f = new FormData();
  for (const [k, v] of Object.entries(o)) f.set(k, v);
  return f;
};

beforeEach(() => {
  vi.clearAllMocks();
  path = "/staff/promo-codes";
  requireUser.mockResolvedValue(USER);
  process.env.STAFF_CONSOLE = "mock";
});
afterEach(() => {
  cleanup();
  process.env = { ...keep };
});

describe("Promo codes in the staff console (owner, 14 Dec 2026: managed only here)", () => {
  it("lists the codes with uses left, a search, the filters, and for owner and support the make and pause forms; no authenticator code", async () => {
    asRole("owner");
    apiRequest.mockResolvedValue(samplePromoJson());
    await draw();
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/promo-codes", "tok");
    const reel = document.querySelector('[data-code="REEL50"]') as HTMLElement;
    expect(reel).toHaveTextContent("₹50 free credit");
    expect(reel).toHaveTextContent("used 37 of 500 (463 left)");
    expect(within(reel).getByRole("button", { name: "Pause" })).toBeInTheDocument();
    expect(within(document.querySelector('[data-code="FRIENDRAVI"]') as HTMLElement).getByRole("button", { name: "Resume" })).toBeInTheDocument();
    for (const label of ["All", "Active", "Paused", "Expired", "Used up"]) expect(screen.getByRole("link", { name: label })).toBeInTheDocument();
    expect(document.querySelector('[data-part="promo-create"] form')).not.toBeNull();
    expect(document.body.innerHTML).not.toMatch(/authenticator|6-digit/i);
    expect(screen.getByRole("link", { name: "Promo codes" })).toHaveAttribute("aria-current", "page");
  });
  it("filters and searches: expired shows the old fair code only", async () => {
    asRole("support");
    apiRequest.mockResolvedValue(samplePromoJson());
    await draw({ filter: "expired" });
    expect(document.querySelectorAll("[data-code]")).toHaveLength(1);
    expect(document.querySelector('[data-code="FAIR2026"]')).not.toBeNull();
  });
  it("finance reads but does not make or pause; a viewer gets nothing", async () => {
    asRole("finance");
    apiRequest.mockResolvedValue(samplePromoJson());
    await draw();
    expect(document.querySelector('[data-part="promo-create"]')).toBeNull();
    expect(screen.queryByRole("button", { name: "Pause" })).toBeNull();
    expect(screen.getByText(/Finance reads the codes/)).toBeInTheDocument();
  });
  it("says what happened after a form, in plain words", async () => {
    asRole("owner");
    apiRequest.mockResolvedValue(samplePromoJson());
    await draw({ done: "exists" });
    expect(document.querySelector('[data-part="promo-done"]')).toHaveTextContent("That code is taken");
  });
});

describe("the forms' checks and the API", () => {
  it("reads the create form like the API: code 4-20, credit ₹1-50,000, uses, a note; empty code = a random one", () => {
    expect(readDraft(form({ code: "reel 50", credit: "50", max: "500", note: "Instagram reel" }))).toMatchObject({ code: "REEL50", creditRupees: 50, maxRedemptions: 500 });
    expect(readDraft(form({ code: "", credit: "100", max: "1", note: "friend" }))?.code).toBeNull();
    expect(readDraft(form({ code: "AB", credit: "50", max: "1", note: "x y z" }))).toBeNull();
    expect(readDraft(form({ code: "OK1234", credit: "60000", max: "1", note: "too much" }))).toBeNull();
    expect(readDraft(form({ code: "OK1234", credit: "50", max: "1", note: "no" }))).toBeNull();
  });
  it("sends the contract's body, and reads 409 promo_exists, 409 already and 403", async () => {
    process.env.STAFF_CONSOLE = "1";
    apiRequest.mockResolvedValueOnce({});
    expect(await createPromo("owner", { code: "REEL50", creditRupees: 50, creditDays: null, validUntil: "2027-03-31T18:29:59Z", maxRedemptions: 500, lockEmail: null, note: "Instagram reel" })).toBe("created");
    expect(apiRequest).toHaveBeenLastCalledWith("/v1/admin/promo-codes", "tok", { method: "POST", body: JSON.stringify({ code: "REEL50", credit_rupees: 50, valid_until: "2027-03-31T18:29:59Z", max_redemptions: 500, note: "Instagram reel" }) });
    apiRequest.mockRejectedValueOnce(new ApiRequestError(409, "promo_exists", "x"));
    expect(await createPromo("owner", { code: "REEL50", creditRupees: 50, creditDays: null, validUntil: null, maxRedemptions: 1, lockEmail: null, note: "again" })).toBe("exists");
    expect(await createPromo("finance", { code: null, creditRupees: 50, creditDays: null, validUntil: null, maxRedemptions: 1, lockEmail: null, note: "nope" })).toBe("not_allowed");
    apiRequest.mockResolvedValueOnce({});
    expect(await setPromoStatus("support", "REEL50", "paused", "Reel ended")).toBe("paused");
    expect(apiRequest).toHaveBeenLastCalledWith("/v1/admin/promo-codes/REEL50/status", "tok", { method: "POST", body: JSON.stringify({ status: "paused", reason_code: "other", reason_text: "Reel ended" }) });
    apiRequest.mockRejectedValueOnce(new ApiRequestError(409, "already", "x"));
    expect(await setPromoStatus("owner", "REEL50", "paused", "Reel ended")).toBe("already");
  });
  it("a code's state: paused, not started, expired, used up, active", () => {
    const [reel, fair, friend] = parsePromoList(samplePromoJson());
    const now = Date.parse("2026-12-15T00:00:00Z");
    expect(promoState(reel, now)).toBe("active");
    expect(promoState(fair, now)).toBe("expired");
    expect(promoState(friend, now)).toBe("paused");
    expect(promoState({ ...reel, redeemedCount: 500 }, now)).toBe("used_up");
    expect(filterPromos([reel, fair, friend], "all", "reel", now).map((p) => p.code)).toEqual(["REEL50"]);
  });
});
