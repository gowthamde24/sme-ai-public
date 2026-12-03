// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";
import { MOCK_SUMMARY, mockActivity, mockQueue } from "@/lib/instant-leads/fixtures";
import type { Summary } from "@/lib/instant-leads/types";

import { InstantLeadsView } from "./view";

const api = vi.hoisted(() => ({ fetchSummary: vi.fn(), fetchActivity: vi.fn(), fetchQueue: vi.fn(), fetchTenant: vi.fn() }));
vi.mock("@/lib/api/instant-leads", () => ({ fetchSummary: api.fetchSummary, fetchActivity: api.fetchActivity, fetchQueue: api.fetchQueue }));
vi.mock("@/lib/api/client", async (original) => ({ ...(await original<typeof import("@/lib/api/client")>()), fetchTenant: api.fetchTenant }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "t", id: "u" }) }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("NOT_FOUND");
  },
  redirect: (to: string) => {
    throw new Error(`REDIRECT ${to}`);
  },
}));

const T = "11111111-1111-4111-8111-111111111111";
const real = (p: ReturnType<typeof mockActivity>) => ({ ...p, items: p.items.map((x, i) => ({ ...x, leadId: `22222222-2222-4222-8222-${String(i).padStart(12, "0")}` })) });
const draw = async (view: "activity" | "queue" = "activity", query: Record<string, string> = {}) => render(await InstantLeadsView({ view, tenantId: T, query }));
const part = (name: string) => document.querySelector(`[data-part="${name}"]`) as HTMLElement;

beforeEach(() => {
  vi.stubEnv("INSTANT_LEADS_SCREENS", "1");
  api.fetchTenant.mockResolvedValue({ role: "owner" });
  api.fetchSummary.mockResolvedValue(MOCK_SUMMARY);
  api.fetchActivity.mockResolvedValue(real(mockActivity("all", null)));
  api.fetchQueue.mockResolvedValue(mockQueue("all"));
});
afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
  vi.clearAllMocks();
});

describe("Instant leads: who gets the page", () => {
  it("is not there while the flag is off, and not for a Viewer", async () => {
    vi.stubEnv("INSTANT_LEADS_SCREENS", "");
    await expect(draw()).rejects.toThrow("NOT_FOUND");
    vi.stubEnv("INSTANT_LEADS_SCREENS", "1");
    api.fetchTenant.mockResolvedValue({ role: "viewer" });
    await expect(draw()).rejects.toThrow("NOT_FOUND");
    expect(api.fetchSummary).not.toHaveBeenCalled();
  });
});

describe("Activity", () => {
  it("says calling is off, shows every source with its count, and each arrival with what happens about the call; no phone number and no raw key", async () => {
    await draw();
    expect(part("il-calling")).toHaveTextContent("Your assistant is not calling new leads yet. They wait in Calls waiting until you choose when it should call.");
    expect(within(part("il-calling")).getByRole("link", { name: "Choose when" })).toHaveAttribute("href", `/app/tenants/${T}/settings/calls`);
    expect(part("il-rule")).toBeNull(); // ONE line, never two boxes
    expect(part("il-simulated")).toBeNull();
    const chips = within(part("il-sources")).getAllByRole("link");
    expect(chips.map((c) => c.getAttribute("data-source"))).toEqual(["all", "meta_ads", "whatsapp", "website", "google_sheets", "portals", "other"]);
    expect(document.body.textContent).not.toContain("Instagram DMs"); // paused
    expect(chips[0]).toHaveTextContent("All4");
    expect(chips[1].textContent).toBe("Meta ads"); // it cannot be connected: no "0" that looks like a quiet source
    const rows = within(part("il-activity")).getAllByRole("listitem");
    expect(rows).toHaveLength(4);
    expect(rows[0]).toHaveTextContent(/First call due /);
    expect(rows[1]).toHaveTextContent(/No name yet.*Next try .*Last try: no answer/);
    expect(rows[2]).toHaveTextContent(/Asked again.*Called .*answered/);
    expect(rows[3]).toHaveTextContent("Not being called: no agreement to be phoned is recorded");
    expect(within(rows[0]).getByRole("link")).toHaveAttribute("href", `/app/tenants/${T}/leads/22222222-2222-4222-8222-000000000000`);
    expect(document.body.textContent).not.toMatch(/\bil\.[a-z_.]+|\+91|\d{10}/);
  });
  it("sends the chosen source and call filter to the API, keeps them in the next page's address, and refuses odd words and cursors", async () => {
    api.fetchActivity.mockResolvedValue({ items: real(mockActivity("all", null)).items.slice(0, 1), nextCursor: "abc123=" });
    await draw("activity", { source: "website", call: "retry", cursor: "p1" });
    expect(api.fetchActivity).toHaveBeenCalledWith("t", T, { source: "website", call: "retry", cursor: "p1" });
    expect(screen.getByRole("link", { name: "Show more" })).toHaveAttribute("href", `/app/tenants/${T}/instant-leads?source=website&call=retry&cursor=abc123%3D`);
    expect(screen.getByRole("link", { name: "Back to the first page" })).toHaveAttribute("href", `/app/tenants/${T}/instant-leads?source=website&call=retry`);
    expect(within(part("il-filter")).getAllByRole("link").map((l) => l.textContent)).toEqual(["Everything", "Waiting for a call", "Will try again", "Called", "Not called"]);
    expect(within(part("il-filter")).getByRole("link", { current: true })).toHaveTextContent("Will try again");
    expect(within(part("il-filter")).getByRole("link", { name: "Called" })).toHaveAttribute("href", `/app/tenants/${T}/instant-leads?source=website&call=called`);
    expect(within(part("il-filter")).getByRole("link", { name: "Everything" })).toHaveAttribute("href", `/app/tenants/${T}/instant-leads?source=website`);
    expect(document.querySelector("[data-part=il-filter] button, [data-part=il-filter] select")).toBeNull(); // no lone filter and no Show button
    cleanup();
    await draw("activity", { source: "nonsense", call: "x", cursor: "a b<" });
    expect(api.fetchActivity).toHaveBeenLastCalledWith("t", T, { source: "all", call: null, cursor: null });
  });
  it("a source with leads on their way says '+N on the way' on its chip, only above 0 (All carries the sum); nothing at 0", async () => {
    api.fetchSummary.mockResolvedValue({ ...MOCK_SUMMARY, sources: MOCK_SUMMARY.sources.map((s) => ({ ...s, pendingCount: s.key === "meta_ads" ? 2 : s.key === "all" ? 2 : 0 })) } satisfies Summary);
    await draw();
    const chip = (k: string) => within(part("il-sources")).getAllByRole("link").find((c) => c.getAttribute("data-source") === k) as HTMLElement;
    expect(chip("meta_ads")).toHaveTextContent("+2 on the way");
    expect(chip("all")).toHaveTextContent("+2 on the way");
    expect(chip("website").textContent).not.toMatch(/on the way/);
    cleanup();
    api.fetchSummary.mockResolvedValue({ ...MOCK_SUMMARY, sources: MOCK_SUMMARY.sources.map((s) => ({ ...s, pendingCount: 0 })) } satisfies Summary);
    await draw();
    expect(document.querySelector('[data-part="il-ontheway"]')).toBeNull();
    expect(document.body.textContent).not.toMatch(/on the way/);
  });
  it("offers the Instagram DMs source only when switched on, or while enquiries are counted under it", async () => {
    const sources = () => within(part("il-sources")).getAllByRole("link").map((c) => c.getAttribute("data-source"));
    await draw("activity", { source: "instagram_dm" });
    expect(sources()).not.toContain("instagram_dm");
    expect(part("il-source-state")).toBeNull();
    cleanup();
    api.fetchSummary.mockResolvedValue({ ...MOCK_SUMMARY, sources: MOCK_SUMMARY.sources.map((s) => (s.key === "instagram_dm" ? { ...s, countTotal: 3 } : s)) } satisfies Summary);
    await draw();
    expect(sources()).toContain("instagram_dm");
    cleanup();
    api.fetchSummary.mockResolvedValue(MOCK_SUMMARY);
    vi.stubEnv("INSTAGRAM_DM_SCREENS", "1");
    await draw();
    expect(sources()).toEqual(["all", "meta_ads", "instagram_dm", "whatsapp", "website", "google_sheets", "portals", "other"]);
  });
  it("Meta ads and Instagram DMs say there is no direct connection; only Meta has another way in, and neither has a Connect button", async () => {
    vi.stubEnv("INSTAGRAM_DM_SCREENS", "1");
    api.fetchActivity.mockResolvedValue({ items: [], nextCursor: null });
    await draw("activity", { source: "meta_ads" });
    expect(part("il-source-state")).toHaveTextContent("A direct connection to Facebook and Instagram ads is not available yet.");
    expect(within(part("il-source-state")).getAllByRole("link").map((l) => l.getAttribute("href"))).toEqual([`/app/tenants/${T}/lead-sources/guides/fb`]);
    expect(part("il-empty")).toBeNull();
    cleanup();
    await draw("activity", { source: "instagram_dm" });
    expect(part("il-source-state")).toHaveTextContent("A direct connection to Instagram messages is not available yet.");
    expect(within(part("il-source-state")).queryAllByRole("link")).toHaveLength(0);
  });
  it("a source not connected or needing attention offers the way to the Lead sources page to an Owner; Sales is told whom to ask", async () => {
    api.fetchActivity.mockResolvedValue({ items: [], nextCursor: null });
    await draw("activity", { source: "portals" });
    expect(within(part("il-source-state")).getAllByRole("link").map((l) => l.getAttribute("href"))).toEqual([`/app/tenants/${T}/lead-sources`, `/app/tenants/${T}/lead-sources/guides/mart`]);
    expect(part("il-empty")).toHaveTextContent("Nothing has arrived here yet.");
    cleanup();
    await draw("activity", { source: "google_sheets" });
    expect(within(part("il-source-state")).getByRole("link", { name: "Fix it" })).toHaveAttribute("href", `/app/tenants/${T}/lead-sources`);
    cleanup();
    api.fetchTenant.mockResolvedValue({ role: "sales" });
    await draw("activity", { source: "portals" });
    expect(within(part("il-source-state")).queryAllByRole("link")).toHaveLength(0);
    expect(part("il-source-state")).toHaveTextContent("Ask the Owner or an Admin to set this up.");
  });
  it("keeps the page and says so when the list cannot be read", async () => {
    api.fetchActivity.mockRejectedValue(new ApiRequestError(500, "internal_error", "x"));
    await draw();
    expect(screen.getByRole("alert")).toHaveTextContent("This list is not available right now.");
    expect(part("il-sources")).not.toBeNull();
  });
});

describe("Queue", () => {
  it("shows the totals, and a held call says why instead of a time", async () => {
    await draw("queue", {});
    expect(part("il-queue-totals")).toHaveTextContent("Waiting for a first call: 1. To try again: 1.");
    const rows = within(part("il-queue")).getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("Waiting: calling is not switched on");
    expect(rows[0].textContent).not.toMatch(/Due /);
    expect(rows[1]).toHaveTextContent(/To try again.*Tries so far: 1 · Last try: no answer.*Due /);
    expect(part("il-filter")).toBeNull();
  });
  it("test calling is labelled Simulated; no rule is said; sample mode says every row is made up", async () => {
    api.fetchSummary.mockResolvedValue({ ...MOCK_SUMMARY, mode: "test", ruleOn: false } satisfies Summary);
    await draw("queue");
    expect(part("il-calling")).toHaveTextContent("These are practice calls. Nobody is phoned.");
    expect(part("il-rule")).toBeNull();
    cleanup();
    vi.stubEnv("INSTANT_LEADS_SCREENS", "mock");
    api.fetchSummary.mockClear();
    api.fetchQueue.mockClear();
    await draw("queue");
    expect(part("il-simulated")).toHaveTextContent("Simulated: every row on this page is made up");
    expect(api.fetchSummary).not.toHaveBeenCalled();
    expect(api.fetchQueue).not.toHaveBeenCalled();
    expect(within(part("il-queue")).queryAllByRole("link")).toHaveLength(0);
  });
});
