import { cleanup, render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { redirectMock, notFoundMock } from "@/test/helpers";

let path = "/staff/alerts";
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
import AlertsPage from "./(console)/alerts/page";
import { navOpen } from "@/lib/staff/nav";
import { sampleAlertsJson, sampleHookFailuresJson } from "@/lib/staff/ops";
import { meJson, overviewJson } from "@/lib/staff/staff-fixtures";
import { parseMe, parseOverview } from "@/lib/staff/types";

const USER = { id: "u1", email: "staff@example.test", accessToken: "tok" };
const keep = { ...process.env };
async function draw(query: Record<string, string> = {}) {
  const body = await (AlertsPage as (p: unknown) => Promise<ReactElement | null>)({ searchParams: Promise.resolve(query) });
  render(await ConsoleLayout({ children: body }));
}
const asRole = (role: "owner" | "support" | "finance" | "viewer") => {
  process.env.STAFF_CONSOLE = "1";
  apiMe.mockResolvedValue(parseMe(meJson(role)));
  apiOverview.mockResolvedValue(parseOverview(overviewJson(role)));
};
const answer = () =>
  apiRequest.mockImplementation(async (url: string) => {
    if (url.startsWith("/v1/admin/alerts")) return sampleAlertsJson(new Date(), false);
    if (url.startsWith("/v1/admin/webhook-failures")) return sampleHookFailuresJson(new Date());
    return {};
  });
const asked = (prefix: string) => apiRequest.mock.calls.some(([url]) => typeof url === "string" && url.startsWith(prefix));

beforeEach(() => {
  vi.clearAllMocks();
  apiRequest.mockReset();
  path = "/staff/alerts";
  requireUser.mockResolvedValue(USER);
});
afterEach(() => {
  cleanup();
  process.env = { ...keep };
});

describe("Alerts: who opens it and who acknowledges (staff console parity P0, 18 Dec 2026)", () => {
  it("the menu opens Alerts to the Owner, Support and Finance (the database's alert list), never a viewer", () => {
    expect(["owner", "support", "finance", "viewer"].map((r) => navOpen("alerts", r))).toEqual([true, true, true, false]);
    expect(["owner", "support", "finance", "viewer"].map((r) => navOpen("launch", r))).toEqual([true, true, false, false]);
  });

  it("owner: the alerts with Acknowledge, and the failing webhooks", async () => {
    asRole("owner");
    answer();
    await draw();
    expect(document.querySelectorAll('[data-part="alerts"] [data-part="ack"]')).toHaveLength(2);
    expect(document.querySelector('[data-part="ack-not-yours"]')).toBeNull();
    expect(document.querySelector('[data-part="webhook-failures"]')).toHaveTextContent("Sample Bricks");
  });

  it("support: the alerts and the failing webhooks, but no Acknowledge button (the database refuses it); a line says who acknowledges", async () => {
    asRole("support");
    answer();
    await draw();
    expect(document.querySelector('[data-part="alerts"]')).toHaveTextContent("A business is running low on credits");
    expect(document.querySelector('[data-part="ack"]')).toBeNull();
    expect(document.querySelectorAll('[data-part="ack-not-yours"]')).toHaveLength(2);
    expect(screen.getAllByText("The Owner or Finance acknowledges alerts.")).toHaveLength(2);
    expect(document.querySelector('[data-part="webhook-failures"]')).not.toBeNull();
  });

  it("finance: opens the page and acknowledges; the failing webhooks are not asked for (the database lets only Owner and Support read them)", async () => {
    asRole("finance");
    answer();
    await draw();
    expect(screen.queryByText("Staff access is required")).toBeNull();
    expect(document.querySelectorAll('[data-part="ack"]')).toHaveLength(2);
    expect(document.querySelector('[data-part="webhook-failures"]')).toBeNull();
    expect(asked("/v1/admin/alerts")).toBe(true);
    expect(asked("/v1/admin/webhook-failures")).toBe(false);
  });

  it("the sample (STAFF_CONSOLE=mock) refuses what the database refuses: finance reads alerts, not webhooks", async () => {
    const { readAlerts, readHookFailures } = await import("@/lib/staff/ops-source");
    process.env.STAFF_CONSOLE = "mock";
    expect((await readAlerts("finance", false)).ok).toBe(true);
    expect((await readHookFailures("finance")).ok).toBe(false);
    expect((await readHookFailures("support")).ok).toBe(true);
  });
});
