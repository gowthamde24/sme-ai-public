import { cleanup, render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";
import { notFoundMock, redirectMock } from "@/test/helpers";

let path = "/staff/notices";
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
import NoticesPage from "./(console)/notices/page";
import { createNotice, endNotice, istToIso, isoToIst, parseStaffNotices, readNoticeForm, sampleNoticesJson } from "@/lib/staff/notices";
import { meJson, overviewJson } from "@/lib/staff/staff-fixtures";
import { parseMe, parseOverview } from "@/lib/staff/types";

const USER = { id: "u1", email: "staff@example.test", accessToken: "tok" };
const keep = { ...process.env };
async function draw(query: Record<string, string> = {}) {
  const body = await (NoticesPage as (p: unknown) => Promise<ReactElement | null>)({ searchParams: Promise.resolve(query) });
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
const NOW = Date.parse("2026-12-15T10:00:00Z");
const GOOD = { kind: "maintenance", audience: "all", starts: "2026-12-15T23:00", ends: "2026-12-15T23:30", text_en: "Planned maintenance tonight.", text_te: "ఈ రాత్రి మెయింటెనెన్స్." };

beforeEach(() => {
  vi.clearAllMocks();
  path = "/staff/notices";
  requireUser.mockResolvedValue(USER);
  process.env.STAFF_CONSOLE = "mock";
});
afterEach(() => {
  cleanup();
  process.env = { ...keep };
});

describe("Notices in the staff console (owner, 15 Dec 2026; C1's contract)", () => {
  it("lists the notices with their state and End now, and the New notice form, for owner and support", async () => {
    asRole("owner");
    apiRequest.mockResolvedValue(sampleNoticesJson());
    await draw();
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/notices", "tok");
    expect(screen.getByText("Showing now")).toBeInTheDocument();
    expect(screen.getByText("Planned")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "End now" })).toHaveLength(2);
    expect(screen.getByRole("button", { name: "Publish" })).toBeDisabled(); // only after a preview that passes
    expect(screen.getByRole("link", { name: /Notices/ })).toHaveAttribute("href", "/staff/notices");
  });
  it("a finance person is told it is not for their role", async () => {
    asRole("finance");
    await draw();
    expect(apiRequest).not.toHaveBeenCalledWith("/v1/admin/notices", "tok");
    expect(screen.queryByRole("button", { name: "Publish" })).toBeNull();
  });
  it("Preview draws the real bar and turns Publish on; a wrong form says why", async () => {
    asRole("support");
    apiRequest.mockResolvedValue({ items: [] });
    const draft = Buffer.from(JSON.stringify({ ...GOOD, ends: "2027-12-31T23:30", starts: "2027-12-31T23:00" })).toString("base64url");
    await draw({ draft });
    expect(screen.getAllByRole("status").some((s) => s.textContent?.includes("Planned maintenance tonight."))).toBe(true);
    expect(screen.getByRole("button", { name: "Publish" })).toBeEnabled();
    cleanup();
    const bad = Buffer.from(JSON.stringify({ ...GOOD, ends: "2027-12-31T23:30", starts: "2027-12-31T23:00", text_en: "x" })).toString("base64url"); // future times, so only the text is wrong (the page checks against the real clock)
    await draw({ draft: bad });
    expect(screen.getByRole("alert")).toHaveTextContent(/English text/);
  });
  it("the form is checked like the API: kind, audience ids, India times, at most 30 days, 3 to 300 characters", () => {
    expect(istToIso("2026-12-15T23:00")).toBe("2026-12-15T23:00:00+05:30");
    expect(isoToIst("2026-12-15T17:30:00Z")).toBe("2026-12-15T23:00");
    const ok = readNoticeForm(form(GOOD), NOW);
    expect(ok).toEqual({ ok: true, draft: { kind: "maintenance", audience: "all", tenantIds: [], startsAt: "2026-12-15T23:00:00+05:30", endsAt: "2026-12-15T23:30:00+05:30", text: { en: "Planned maintenance tonight.", te: "ఈ రాత్రి మెయింటెనెన్స్." }, reason: "" } });
    for (const bad of [{ kind: "party" } as Record<string, string>, { audience: "selected", businesses: "" }, { audience: "selected", businesses: "nope" }, { ends: "2026-12-15T22:00" }, { ends: "2027-02-15T22:00" }, { starts: "2026-12-14T08:00", ends: "2026-12-14T09:00" }, { text_en: "hi" }, { text_hi: "x".repeat(301) }, { reason: "x" }])
      expect(readNoticeForm(form({ ...GOOD, ...bad }), NOW).ok, JSON.stringify(bad)).toBe(false);
    const sel = readNoticeForm(form({ ...GOOD, audience: "selected", businesses: "00000000-0000-4000-8000-000000000002\n00000000-0000-4000-8000-000000000002, 00000000-0000-4000-8000-000000000003" }), NOW);
    expect(sel.ok && sel.draft.tenantIds).toEqual(["00000000-0000-4000-8000-000000000002", "00000000-0000-4000-8000-000000000003"]);
  });
  it("Publish and End now go to C1's routes; refusals become plain outcomes", async () => {
    process.env.STAFF_CONSOLE = "1";
    const read = readNoticeForm(form(GOOD), NOW);
    if (!read.ok) throw new Error("form");
    apiRequest.mockResolvedValueOnce({});
    expect(await createNotice("owner", read.draft)).toBe("created");
    expect(apiRequest).toHaveBeenCalledWith("/v1/admin/notices", "tok", { method: "POST", body: JSON.stringify({ kind: "maintenance", audience: "all", starts_at: "2026-12-15T23:00:00+05:30", ends_at: "2026-12-15T23:30:00+05:30", text: { en: "Planned maintenance tonight.", te: "ఈ రాత్రి మెయింటెనెన్స్." } }) });
    apiRequest.mockRejectedValueOnce(new ApiRequestError(422, "validation_error", "x"));
    expect(await createNotice("owner", read.draft)).toBe("invalid");
    expect(await createNotice("finance", read.draft)).toBe("not_allowed");
    apiRequest.mockResolvedValueOnce({});
    expect(await endNotice("support", "n1")).toBe("ended");
    expect(apiRequest).toHaveBeenLastCalledWith("/v1/admin/notices/n1/end", "tok", { method: "POST", body: "{}" });
    expect(await endNotice("owner", "../x")).toBe("invalid");
  });
  it("reads C1's list shape and refuses an odd one", () => {
    expect(parseStaffNotices(sampleNoticesJson(NOW)).map((n) => n.state)).toEqual(["live", "scheduled"]);
    expect(() => parseStaffNotices({ items: [{ id: "x", kind: "party" }] })).toThrow();
  });
});
