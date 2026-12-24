import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { answerOf, itemsOf, newBatch } from "@/lib/outreach/mock";

const h = vi.hoisted(() => ({ batch: vi.fn(), items: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: () => undefined }), notFound: () => { throw new Error("404"); } }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
vi.mock("@/lib/outreach/source", () => ({ readBatch: (...a: unknown[]) => h.batch(...a), readItems: (...a: unknown[]) => h.items(...a) }));
vi.mock("@/lib/screens/flag", async (orig) => ({ ...(await orig<typeof import("@/lib/screens/flag")>()), outreachScreens: () => "on" }));
vi.mock("../../../lead-context", () => ({ leadContext: async () => ({ ok: true, ctx: { accessToken: "t", userId: "u", tenant: { role: "owner" }, pack: null } }) }));
vi.mock("../../../outreach-actions", () => ({ approveBatchAction: vi.fn(), batchControlAction: vi.fn(), excludeAction: vi.fn() }));

import BatchPage from "./page";

const ID = "22222222-2222-4222-8222-222222222222";
const t0 = new Date("2026-10-27T10:00:00.000Z");
const batch = newBatch({ batchId: ID, name: "Leads", goal: "site_visit", channel: "call", language: "te", who: { kind: "source", source: "indiamart", status: "new", since: null }, questions: [], messageText: null, windowDays: 7, maxCallsPerDay: null, maxTotalMinutes: null }, t0);
const open = async (query: Record<string, string> = {}) => render(await BatchPage({ params: Promise.resolve({ tenantId: ID, batchId: ID }), searchParams: Promise.resolve(query) } as never));
beforeEach(() => {
  h.batch.mockResolvedValue(answerOf(batch, t0));
  h.items.mockReset();
});
afterEach(cleanup);

describe("the people of a plan, page by page", () => {
  it("links to the next page with the API's own cursor, and reads that page", async () => {
    h.items.mockResolvedValue({ items: itemsOf(batch, t0), nextCursor: "a b=" });
    await open();
    expect(h.items.mock.calls.map((c) => c[2])).toEqual([null]);
    expect(document.querySelector('[data-part="people-pages"] a')).toHaveAttribute("href", expect.stringMatching(/\?people=1&after=a%20b%3D#people$/));
    cleanup();
    h.items.mockReset().mockResolvedValue({ items: itemsOf(batch, t0), nextCursor: null });
    await open({ people: "1", after: "a b=" });
    expect(h.items.mock.calls.map((c) => c[2])).toEqual(["a b=", undefined]);
    expect(screen.getByRole("link", { name: "Back to the first page" })).toBeInTheDocument();
  });
  it("says that the people could not be read, and the plan stays", async () => {
    h.items.mockResolvedValue(null);
    await open();
    expect(screen.getByRole("alert")).toHaveTextContent("We could not read the people just now.");
    expect(screen.getByRole("heading", { level: 1, name: "Leads" })).toBeInTheDocument();
  });
});
