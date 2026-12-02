import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ role: "owner", check: vi.fn(), statement: vi.fn() }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`redirect:${to}`); } }));
vi.mock("@/lib/api/credits", async (orig) => ({ ...(await orig<typeof import("@/lib/api/credits")>()), checkPayments: (...a: unknown[]) => h.check(...a), getStatement: (...a: unknown[]) => h.statement(...a) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", accessToken: "tok" }) }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ role: h.role }) }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { checkPaymentsAction, loadStatementRangeAction } from "./credits-actions";

const T = "22222222-2222-4222-8222-222222222222";
const BACK = `/app/tenants/${T}/billing?tab=statement`;
const go = async () => {
  try {
    await checkPaymentsAction(T);
  } catch (e) {
    return (e as Error).message;
  }
  return "no redirect";
};
beforeEach(() => {
  h.role = "owner";
  h.check.mockReset();
  h.statement.mockReset().mockResolvedValue({ items: [], hasMore: false, nextBefore: null, balanceText: "", openingText: null, closingText: null });
});

describe("Check my payments (a form, no script)", () => {
  it("the counts come back in the address of the Statement tab", async () => {
    h.check.mockResolvedValue({ checked: 3, settled: 1, failed: 0 });
    expect(await go()).toBe(`redirect:${BACK}&check=ok&c=3&s=1&f=0`);
    expect(h.check).toHaveBeenCalledWith("tok", T);
  });
  it("a server error, a lost line or an unreadable answer is 'unconfirmed' (a payment may have been added), never 'nothing happened'", async () => {
    h.check.mockRejectedValueOnce(new ApiRequestError(500, "boom", "x"));
    expect(await go()).toBe(`redirect:${BACK}&check=unconfirmed`);
    h.check.mockRejectedValueOnce(new Error("network"));
    expect(await go()).toBe(`redirect:${BACK}&check=unconfirmed`);
    h.check.mockResolvedValueOnce(null);
    expect(await go()).toBe(`redirect:${BACK}&check=unconfirmed`);
  });
  it("only the Owner: anybody else comes back with 'forbidden' and the API is not asked; a rejected session goes to sign-in", async () => {
    for (const role of ["admin", "sales", "viewer"]) {
      h.role = role;
      expect(await go()).toBe(`redirect:${BACK}&check=forbidden`);
    }
    expect(h.check).not.toHaveBeenCalled();
    h.role = "owner";
    h.check.mockRejectedValueOnce(new ApiAuthError("x"));
    expect(await go()).toBe("redirect:/login");
  });
});

describe("Show earlier inside a period", () => {
  it("asks for the next page with the same two dates; bad dates are never sent", async () => {
    expect((await loadStatementRangeAction(T, "2026-11-01", "2026-11-30", "cur")).ok).toBe(true);
    expect(h.statement).toHaveBeenCalledWith("tok", T, "cur", { from: "2026-11-01", to: "2026-11-30" });
    h.statement.mockClear();
    expect(await loadStatementRangeAction(T, "2026-11-30", "2026-11-01", "cur")).toEqual({ ok: false, error: "unavailable" });
    expect(await loadStatementRangeAction(T, "x", "y", null)).toEqual({ ok: false, error: "unavailable" });
    expect(h.statement).not.toHaveBeenCalled();
  });
});
