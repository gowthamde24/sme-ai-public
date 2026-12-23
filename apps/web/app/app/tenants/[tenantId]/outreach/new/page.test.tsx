import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ leads: vi.fn(), cards: vi.fn() }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`NEXT_REDIRECT:${to}`); }, notFound: () => { throw new Error("NEXT_NOT_FOUND"); }, useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }) }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
vi.mock("../../lead-context", () => ({ leadContext: async () => ({ ok: true, ctx: { accessToken: "tok", userId: "u", tenantId: T, tenant: { role: "owner" }, pack: null } }) }));
vi.mock("@/lib/api/lead-desk", async (orig) => ({ ...(await orig<typeof import("@/lib/api/lead-desk")>()), listDeskLeads: (...a: unknown[]) => h.leads(...a) }));
vi.mock("@/lib/sources/server", () => ({ cardsMode: () => "on", sourcesApiFor: () => ({ cards: h.cards }) }));
vi.mock("@/lib/screens/flag", async (orig) => ({ ...(await orig<typeof import("@/lib/screens/flag")>()), outreachScreens: () => "on" }));

const T = "11111111-1111-4111-8111-111111111111";
import NewPlanPage from "./page";

const draw = async (query: Record<string, string>) => render(await NewPlanPage({ params: Promise.resolve({ tenantId: T }), searchParams: Promise.resolve(query) } as never));
beforeEach(() => {
  h.leads.mockReset().mockResolvedValue({ leads: [], nextCursor: null });
  h.cards.mockReset().mockResolvedValue({ ok: true, data: [{ kind: "indiamart", status: "connected" }] });
});
afterEach(cleanup);

describe("New campaign: whom first, never a dead end (review of #1720)", () => {
  it("without a source it asks 'Whom do you want to contact?': a file, a Google Sheet, a pasted list; More holds the rest, connected first, no webhook", async () => {
    await draw({});
    expect(screen.getByRole("heading", { level: 1, name: "Whom do you want to contact?" })).toBeInTheDocument();
    const easy = [...document.querySelectorAll('[data-part="whom"] a')].map((a) => a.getAttribute("data-source"));
    expect(easy).toEqual(["excel_upload", "google_sheet", "pasted_list"]);
    const more = [...document.querySelectorAll('[data-part="whom-more"] a')].map((a) => a.getAttribute("data-source"));
    expect(more[0]).toBe("indiamart");
    expect(more).not.toContain("webhook");
  });
  it("a file with nobody from earlier files: says so and leads straight to the upload (no plan form)", async () => {
    await draw({ source: "excel_upload" });
    expect(document.querySelector('[data-part="from-none"]')).toHaveTextContent("There are no leads from here yet.");
    expect(screen.getByRole("link", { name: "Upload a new file" })).toHaveAttribute("href", `/app/tenants/${T}/import`);
    expect(document.querySelector('[data-choice="earlier"]')).toBeNull();
    expect(document.querySelector('[data-part="batch-form"]')).toBeNull();
    // a count of 0 never blocks: the server counts more people than this page (re-check of #1720)
    expect(screen.getByRole("link", { name: "Continue anyway" })).toHaveAttribute("href", `/app/tenants/${T}/outreach/new?source=excel_upload&use=earlier`);
  });
  it("'Continue anyway' with a count of 0 opens the form, with the line that earlier files are included", async () => {
    await draw({ source: "excel_upload", use: "earlier" });
    expect(document.querySelector('[data-part="batch-form"]')).not.toBeNull();
    expect(document.querySelector('[data-part="earlier-note"]')).toHaveTextContent("This includes people from earlier files");
  });
  it("a file with people from earlier files: upload a new one, or use them, with their number", async () => {
    h.leads.mockResolvedValue({ leads: [{}, {}, {}], nextCursor: null });
    await draw({ source: "excel_upload" });
    expect(screen.getByRole("link", { name: "Use people from earlier ones (3)" })).toHaveAttribute("href", `/app/tenants/${T}/outreach/new?source=excel_upload&use=earlier`);
    expect(screen.getByRole("link", { name: "Upload a new file" })).toBeInTheDocument();
  });
  it("a portal with 0 leads: says so in plain words, offers adding leads and 'Continue anyway'", async () => {
    await draw({ source: "justdial" });
    expect(document.querySelector('[data-part="from-none"]')).toHaveTextContent("There are no leads from here yet.");
    expect(document.querySelector('[data-part="batch-form"]')).toBeNull();
    expect(screen.getByRole("link", { name: "Continue anyway" })).toHaveAttribute("href", `/app/tenants/${T}/outreach/new?source=justdial&use=earlier`);
  });
  it("more than 100 earlier people say 100+; exactly 100 says 100", async () => {
    const page = (n: number, next: string | null) => ({ leads: Array.from({ length: n }, () => ({})), nextCursor: next });
    h.leads.mockResolvedValueOnce(page(25, "a")).mockResolvedValueOnce(page(25, "b")).mockResolvedValueOnce(page(25, "c")).mockResolvedValueOnce(page(25, null));
    await draw({ source: "excel_upload" });
    expect(screen.getByRole("link", { name: "Use people from earlier ones (100)" })).toBeInTheDocument();
    cleanup();
    h.leads.mockResolvedValue(page(25, "more"));
    await draw({ source: "excel_upload" });
    expect(screen.getByRole("link", { name: "Use people from earlier ones (100+)" })).toBeInTheDocument();
  });
  it("a portal with leads, or 'use earlier' with leads, opens the plan form", async () => {
    h.leads.mockResolvedValue({ leads: [{}], nextCursor: null });
    await draw({ source: "justdial" });
    expect(document.querySelector('[data-part="batch-form"]')).not.toBeNull();
    cleanup();
    await draw({ source: "excel_upload", use: "earlier" });
    expect(document.querySelector('[data-part="batch-form"]')).not.toBeNull();
  });
});
