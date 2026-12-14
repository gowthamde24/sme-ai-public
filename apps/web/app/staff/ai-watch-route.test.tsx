import { cleanup, render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";
import { notFoundMock, redirectMock } from "@/test/helpers";

let path = "/staff/ai-watch";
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
import AiWatchPage from "./(console)/ai-watch/page";
import { filterAiWatch, parseAiWatch, readLimitForm, sampleAiWatchJson, setAiLimit, sortAiWatch } from "@/lib/staff/ai-watch";
import { meJson, overviewJson } from "@/lib/staff/staff-fixtures";
import { parseMe, parseOverview } from "@/lib/staff/types";

const USER = { id: "u1", email: "staff@example.test", accessToken: "tok" };
const keep = { ...process.env };
async function draw(query: Record<string, string> = {}) {
  const body = await (AiWatchPage as (p: unknown) => Promise<ReactElement | null>)({ searchParams: Promise.resolve(query) });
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
  path = "/staff/ai-watch";
  requireUser.mockResolvedValue(USER);
  process.env.STAFF_CONSOLE = "mock";
});
afterEach(() => {
  cleanup();
  process.env = { ...keep };
});

describe("AI watch in the staff console (C1, 14 Dec 2026: the payer pause)", () => {
  it("lists today's AI spend, paused first, with the day-limit form for owner and support", async () => {
    asRole("owner");
    apiRequest.mockResolvedValue(sampleAiWatchJson());
    await draw();
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/ai-watch", "tok");
    const rows = document.querySelectorAll("[data-part='ai-watch-list'] li");
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveTextContent("Sample Salon");
    expect(rows[0]).toHaveTextContent("Paused");
    expect(rows[0]).toHaveTextContent("₹150 of ₹150 today (100%)");
    expect(screen.getAllByRole("button", { name: "Set limit" })).toHaveLength(3);
  });
  it("finance has no access", async () => {
    asRole("finance");
    await draw();
    expect(apiRequest).not.toHaveBeenCalledWith("/v1/admin/ai-watch", "tok");
    expect(document.querySelector("[data-part='ai-watch-list']")).toBeNull();
  });
  it("reads strictly, sorts paused then nearest, filters", () => {
    const rows = parseAiWatch(sampleAiWatchJson());
    expect(sortAiWatch(rows).map((r) => r.name)).toEqual(["Sample Salon", "Sample Coaching", "Sample Silks"]);
    expect(filterAiWatch(rows, "near").map((r) => r.name)).toEqual(["Sample Coaching"]);
    expect(filterAiWatch(rows, "payer")).toHaveLength(2);
    expect(() => parseAiWatch({ items: [{ ...sampleAiWatchJson().items[0], paused: "yes" }] })).toThrow();
  });
  it("sends the day limit in rupees (or null = the plan's own) with a reason; checks the form first", async () => {
    const t = "00000000-0000-4000-8000-000000000002";
    expect(readLimitForm(form({ tenant: t, rupees: "300", reason: "payer asked" }))).toEqual({ tenantId: t, dayRupees: 300, reason: "payer asked" });
    expect(readLimitForm(form({ tenant: t, rupees: "", reason: "back to plan" }))?.dayRupees).toBeNull();
    for (const bad of [{ tenant: t, rupees: "501", reason: "x y z" }, { tenant: t, rupees: "1.5", reason: "x y z" }, { tenant: t, rupees: "10", reason: "x" }, { tenant: "nope", rupees: "10", reason: "x y z" }]) expect(readLimitForm(form(bad))).toBeNull();
    process.env.STAFF_CONSOLE = "1";
    apiRequest.mockResolvedValueOnce(null);
    expect(await setAiLimit("support", t, 300, "payer asked")).toBe("raised");
    expect(apiRequest).toHaveBeenCalledWith(`/v1/admin/businesses/${t}/ai-limit`, "tok", { method: "PUT", body: JSON.stringify({ day_rupees: 300, reason_code: "other", reason_text: "payer asked" }) });
    apiRequest.mockRejectedValueOnce(new ApiRequestError(422, "validation_error", "x"));
    expect(await setAiLimit("owner", t, null, "back")).toBe("invalid");
    expect(await setAiLimit("finance", t, 10, "nope")).toBe("not_allowed");
  });
});
