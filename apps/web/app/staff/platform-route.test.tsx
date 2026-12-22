import { cleanup, render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";
import { redirectMock, notFoundMock } from "@/test/helpers";

let path = "/staff/platform";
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
import PlatformPage from "./(console)/platform/page";
import { LEGAL_VERSION } from "@/lib/legal/version";
import { activeNav } from "@/lib/staff/nav-active";
import { NAV, navOpen } from "@/lib/staff/nav";
import { parsePlatform, samplePlatformSettingsJson } from "@/lib/staff/platform-settings";
import { meJson, overviewJson } from "@/lib/staff/staff-fixtures";
import { parseMe, parseOverview } from "@/lib/staff/types";

const USER = { id: "u1", email: "staff@example.test", accessToken: "tok" };
const keep = { ...process.env };
async function draw() {
  const body = await (PlatformPage as () => Promise<ReactElement | null>)();
  render(await ConsoleLayout({ children: body }));
}
const asRole = (role: "owner" | "support" | "finance", answer: unknown) => {
  process.env.STAFF_CONSOLE = "1";
  apiMe.mockResolvedValue(parseMe(meJson(role)));
  apiOverview.mockResolvedValue(parseOverview(overviewJson(role)));
  apiRequest.mockImplementation(async (url: string) => {
    if (url === "/v1/admin/platform/settings") {
      if (answer instanceof Error) throw answer;
      return answer;
    }
    return {};
  });
};

beforeEach(() => {
  vi.clearAllMocks();
  apiRequest.mockReset();
  path = "/staff/platform";
  requireUser.mockResolvedValue(USER);
});
afterEach(() => {
  cleanup();
  process.env = { ...keep };
});

describe("Platform (staff console P0, C1's #1572 platform read)", () => {
  it("is in the menu for owner, support and finance (never a viewer) and lit on its page", () => {
    expect(NAV.find((x) => x.key === "platform")).toMatchObject({ label: "Platform", href: "/staff/platform" });
    expect(["owner", "support", "finance", "viewer"].map((r) => navOpen("platform", r))).toEqual([true, true, true, false]);
    expect(activeNav("/staff/platform")).toBe("platform");
  });

  it("switches, versions and prices read 'Same' when everything agrees; read-only", async () => {
    asRole("finance", samplePlatformSettingsJson());
    await draw();
    // the switches staff may change are on this page (moved from Numbers and channels, 18 Dec 2026): finance sees them, without buttons
    expect(document.querySelector('[data-part="platform-switches"]')).toHaveTextContent("3 of 10 picked today (India day)");
    expect(document.querySelector('[data-part="platform-switches-read"]')).toHaveTextContent("Sign-ups");
    expect(document.querySelector('[data-kind="terms"]')).toHaveTextContent(`web ${LEGAL_VERSION} · API ${LEGAL_VERSION} · database ${LEGAL_VERSION}`);
    expect(document.querySelector('[data-part="platform-versions"]')).not.toHaveTextContent("DIFFERENT");
    expect(document.querySelector('[data-part="platform-prices"]')).not.toHaveTextContent("DIFFERENT");
    expect(document.querySelector('[data-part="platform-api-flags"]')).toHaveTextContent("phone picker");
    expect(document.querySelector('[data-part="platform"] button, [data-part="platform"] form')).toBeNull();
  });

  it("a charged price or a version that differs from the site is marked DIFFERENT; WhatsApp stopped is red", async () => {
    const j = samplePlatformSettingsJson();
    asRole("owner", { ...j, flags: { outbox_enabled: false }, prices: { ...j.prices, settings: { ...j.prices.settings, extra_number_paise: 59900 } }, versions: { ...j.versions, privacy: { api: "2026-12-02", database: LEGAL_VERSION, mismatch: true } } });
    await draw();
    expect(document.querySelector('[data-price="Extra number, a month"]')).toHaveTextContent("charged ₹599 · the site shows ₹499");
    expect(document.querySelector('[data-price="Extra number, a month"]')).toHaveTextContent("DIFFERENT");
    expect(document.querySelector('[data-kind="privacy"]')).toHaveTextContent("DIFFERENT");
    expect(screen.getByText("STOPPED: no WhatsApp message goes out")).toHaveClass("bad");
    // the staff Owner gets the switch buttons here, from the same read
    expect(document.querySelector('[data-part="picker-switch"]')).toHaveTextContent("Turn the picker off");
    expect(document.querySelector('[data-part="outbox-switch"]')).toHaveTextContent("Start WhatsApp sending again");
    expect(apiRequest.mock.calls.filter(([url]) => url === "/v1/admin/platform/settings")).toHaveLength(1);
  });

  it("a part the API did not send is 'not known', never a guess; a server without the route says 'Not available yet'", async () => {
    const v = parsePlatform({});
    expect(v.controls).toEqual({ picker: null, outboxOn: null, numberRentOn: null, termsRequired: null, billingEnforced: null, lapseErasure: null, plans: [] }); // no switch buttons on a guess
    expect(v.switches.find((x) => x.label === "Sign-ups")?.value).toBe("not known");
    expect(v.prices.every((p) => p.same === null)).toBe(true);
    expect(v.versions.every((x) => x.same === null)).toBe(true);
    asRole("support", new ApiRequestError(404, "not_found", "Not found."));
    await draw();
    expect(document.querySelector('[data-part="not-on"]')).not.toBeNull();
  });
});
