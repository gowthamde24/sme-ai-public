import { cleanup, render, screen, within } from "@testing-library/react";
import type { ReactElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { NotFoundSignal, RedirectError, notFoundMock, redirectMock } from "@/test/helpers";

let path = "/staff/early-access";
const requireUser = vi.fn();
vi.mock("next/navigation", () => ({ redirect: (to: string) => redirectMock(to), notFound: () => notFoundMock(), useRouter: () => ({ refresh: vi.fn() }), usePathname: () => path.split("?")[0] }));
// these tests are the old list, which the page draws while the early-access INBOX route answers 404 (ADMIN_ACTIONS off); the inbox has its own tests (lib/staff/inbox.test.tsx)
vi.mock("@/lib/staff/inbox-source", () => ({ readInboxList: async () => ({ ok: false, failure: "not_found" }), readInboxDetail: async () => ({ ok: false, failure: "not_found" }), readCanned: async () => [] }));
vi.mock("next/headers", () => ({ headers: async () => ({ get: (k: string) => (k === "x-sme-path" ? path : null) }) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => requireUser() }));
vi.mock("@/lib/supabase/server", () => ({ createSupabaseServerClient: async () => ({ auth: { signOut: vi.fn() } }) }));
vi.mock("react", async (importOriginal) => ({ ...(await importOriginal<typeof import("react")>()), cache: <T,>(fn: T) => fn })); // one read per call in a test (the real cache is per request)
const apiMe = vi.fn();
const apiOverview = vi.fn();
const apiEarlyAccess = vi.fn();
vi.mock("@/lib/staff/api", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/staff/api")>()), apiMe: (...a: unknown[]) => apiMe(...a), apiOverview: (...a: unknown[]) => apiOverview(...a), apiEarlyAccess: (...a: unknown[]) => apiEarlyAccess(...a) }));

import ConsoleLayout from "./(console)/layout";
import EarlyAccessPage from "./(console)/early-access/page";
import { SAMPLE_EARLY_ACCESS_JSON, parseEarlyAccess } from "@/lib/staff/early-access";
import { meJson, overviewJson } from "@/lib/staff/staff-fixtures";
import { parseMe, parseOverview } from "@/lib/staff/types";

const USER = { id: "u1", email: "staff@example.test", accessToken: "tok" };
const keep = { ...process.env };

/** The page the way Next draws it: the console's layout around the page. */
async function draw(query: Record<string, string> = {}) {
  const body = await (EarlyAccessPage as (p: unknown) => Promise<ReactElement | null>)({ searchParams: Promise.resolve(query) });
  render(await ConsoleLayout({ children: body }));
}

beforeEach(() => {
  vi.clearAllMocks();
  path = "/staff/early-access";
  requireUser.mockResolvedValue(USER);
  process.env.STAFF_CONSOLE = "mock";
});
afterEach(() => {
  cleanup();
  process.env = { ...keep };
});

describe("Early access requests, the flag", () => {
  it("with the console off the page is a plain 404 and nothing is read", async () => {
    for (const v of [undefined, "", "0", "true"]) {
      if (v === undefined) delete process.env.STAFF_CONSOLE;
      else process.env.STAFF_CONSOLE = v;
      await expect(draw()).rejects.toThrow(NotFoundSignal);
    }
    expect(requireUser).not.toHaveBeenCalled();
    expect(apiEarlyAccess).not.toHaveBeenCalled();
  });
});

describe("Early access requests, the sample (mock) source", () => {
  it("draws the title, the counters and the people, with the staff-log line and where the contact details are", async () => {
    await draw();
    expect(screen.getAllByText("Other").length).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { level: 1, name: "Early access requests" })).toBeInTheDocument();
    expect(screen.getByText(/written to the staff log/)).toBeInTheDocument();
    expect(screen.getByText("Contact details are in the hello inbox.")).toBeInTheDocument();
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveTextContent("Sample Person A");
    expect(rows[0]).toHaveTextContent("Other");
    expect(rows[0]).toHaveTextContent("తెలుగు");
    expect(rows[0]).toHaveTextContent("Sent");
    expect(rows[1]).toHaveTextContent("Not sent");
    const byType = document.querySelector("[data-part=by-business-type]") as HTMLElement;
    expect(byType).toHaveTextContent("Other: 3");
    expect((document.querySelector("[data-part=by-language]") as HTMLElement)).toHaveTextContent("हिन्दी: 1");
    expect(screen.getByRole("link", { name: "Early access requests" })).toHaveAttribute("aria-current", "page");
    expect(apiEarlyAccess).not.toHaveBeenCalled(); // the sample, not the API
  });
  it("names the kinds of business in the page's language, and shows a word it does not know as it is", async () => {
    process.env.STAFF_CONSOLE = "1";
    apiMe.mockResolvedValue(parseMe(meJson("owner")));
    apiOverview.mockResolvedValue(parseOverview(overviewJson("owner", new Date())));
    const [a, b] = SAMPLE_EARLY_ACCESS_JSON.items;
    apiEarlyAccess.mockResolvedValue(parseEarlyAccess({ ...SAMPLE_EARLY_ACCESS_JSON, items: [{ ...a, business_type: "textiles" }, { ...b, business_type: "newkind" }], by_business_type: [{ key: "textiles", count: 1 }, { key: "newkind", count: 1 }] }));
    await draw({ lang: "hi" });
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("कपड़ा");
    expect(rows[1]).toHaveTextContent("newkind");
    expect(document.querySelector("[data-part=by-business-type]")).toHaveTextContent("कपड़ा: 1");
  });
  it("has no phone number, no e-mail, no mail or call link, no search box, no form; the only controls are each row's status and (owner) delete on request (work order item 2, 13 Dec 2026)", async () => {
    await draw();
    const page = document.querySelector("[data-part=early-access]") as HTMLElement;
    expect(page.querySelectorAll("a[href^='mailto:'], a[href^='tel:'], form, input, textarea")).toHaveLength(0);
    const rows = page.querySelectorAll("[data-part=early-actions]").length;
    expect(rows).toBeGreaterThan(0);
    expect(page.querySelectorAll("select")).toHaveLength(rows);
    expect([...page.querySelectorAll("button")].every((b) => b.getAttribute("data-part") === "early-delete")).toBe(true);
    expect(page.textContent).not.toMatch(/@|\+91|\d{10}/);
    expect(screen.queryByRole("searchbox", { name: /name|town|phone/i })).toBeNull();
  });
  it("says 'No requests yet' when nobody has asked, in the page's language", async () => {
    process.env.STAFF_CONSOLE = "1";
    apiMe.mockResolvedValue(parseMe(meJson("owner")));
    apiOverview.mockResolvedValue(parseOverview(overviewJson("owner", new Date())));
    apiEarlyAccess.mockResolvedValue(parseEarlyAccess({ items: [], next_cursor: null, total: 0, hello_pending: 0, by_business_type: [], by_language: [] }));
    await draw();
    expect(screen.getByText("No requests yet")).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
    cleanup();
    await draw({ lang: "kn" });
    expect(screen.getByText("ಇನ್ನೂ ಯಾವುದೇ ವಿನಂತಿ ಇಲ್ಲ")).toBeInTheDocument();
  });
  it("?lang= chooses the page's words (English, Telugu, Hindi, Kannada); anything else is English; the console around it stays English", async () => {
    await draw({ lang: "te" });
    expect(screen.getByRole("heading", { level: 1, name: "ముందస్తు యాక్సెస్ అభ్యర్థనలు" })).toBeInTheDocument();
    expect(document.querySelector("[data-part=early-access]")).toHaveAttribute("lang", "te");
    expect(screen.getByText("Overview")).toBeInTheDocument(); // the menu is English
    cleanup();
    await draw({ lang: "hi" });
    expect(screen.getByRole("heading", { level: 1, name: "शुरुआती पहुँच के अनुरोध" })).toBeInTheDocument();
    cleanup();
    await draw({ lang: "fr" });
    expect(screen.getByRole("heading", { level: 1, name: "Early access requests" })).toBeInTheDocument();
    expect(document.querySelector("[data-part=early-access]")).toHaveAttribute("lang", "en");
  });
  it("the language chips keep the language in the address", async () => {
    await draw({ lang: "te" });
    const chips = within(screen.getByRole("navigation", { name: "పేజీ భాష" })).getAllByRole("link");
    expect(chips.map((c) => c.getAttribute("href"))).toEqual(["/staff/early-access", "/staff/early-access?lang=te", "/staff/early-access?lang=hi", "/staff/early-access?lang=kn"]);
    expect(chips[1]).toHaveAttribute("aria-current", "true");
  });
  it("support may read it; finance is told it is not for the role, and its menu item is not a link", async () => {
    path = "/staff/early-access?role=support";
    await draw();
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Early access requests" })).toHaveAttribute("href", "/staff/early-access?role=support");
    cleanup();
    path = "/staff/early-access?role=finance";
    await draw();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.getByText("Early access requests are read by the owner and support staff.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Early access requests" })).toBeNull();
  });
});

describe("Early access requests, the real API source", () => {
  beforeEach(() => {
    process.env.STAFF_CONSOLE = "1";
    apiMe.mockResolvedValue(parseMe(meJson("support")));
    apiOverview.mockResolvedValue(parseOverview(overviewJson("support", new Date())));
  });
  it("asks the API for the page marker it was given, and offers 'Older' and '← Newest' with it", async () => {
    apiEarlyAccess.mockResolvedValue(parseEarlyAccess({ ...SAMPLE_EARLY_ACCESS_JSON, next_cursor: "abc_DEF-123", total: 120 }));
    await draw({ cursor: "m1" });
    expect(apiEarlyAccess).toHaveBeenCalledWith("tok", "m1");
    expect(screen.getByRole("link", { name: "Older →" })).toHaveAttribute("href", "/staff/early-access?cursor=abc_DEF-123");
    expect(screen.getByRole("link", { name: "← Newest" })).toHaveAttribute("href", "/staff/early-access");
    expect(screen.getByText("Showing 3 of 120")).toBeInTheDocument();
  });
  it("the first page has no '← Newest' and the last no 'Older'; a marker longer than 400 is not passed on", async () => {
    apiEarlyAccess.mockResolvedValue(parseEarlyAccess(SAMPLE_EARLY_ACCESS_JSON));
    await draw({ cursor: "x".repeat(401) });
    expect(apiEarlyAccess).toHaveBeenCalledWith("tok", null);
    expect(screen.queryByRole("link", { name: "Older →" })).toBeNull();
    expect(screen.queryByRole("link", { name: "← Newest" })).toBeNull();
  });
  it("403 draws the plain 'not for your role' words; 401 sends to the signed-out page; anything else is 'could not load', never a detail", async () => {
    apiEarlyAccess.mockRejectedValue(new ApiRequestError(403, "second_factor_required", "Some detail the screen must not show."));
    await draw();
    expect(screen.getByText("Early access requests are read by the owner and support staff.")).toBeInTheDocument();
    expect(screen.queryByText(/second_factor|Some detail/)).toBeNull();
    cleanup();
    apiEarlyAccess.mockRejectedValue(new ApiAuthError("The API rejected the session."));
    await expect(draw()).rejects.toThrow(RedirectError);
    apiEarlyAccess.mockRejectedValue(new ApiRequestError(500, "boom", "Internal detail 123"));
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    await draw();
    expect(screen.queryByText(/Internal detail/)).toBeNull();
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
});
