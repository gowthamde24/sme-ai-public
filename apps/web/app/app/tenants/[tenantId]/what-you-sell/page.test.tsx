import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { pageJson, summaryJson } from "@/lib/api/catalogue-fixtures";
import { workspacePack } from "@/lib/packs/pack-test-kit";
import { NotFoundSignal, RedirectError, notFoundMock, redirectMock } from "@/test/helpers";

const requireUser = vi.fn();
const fetchTenant = vi.fn();
const readPack = vi.fn();
const request = vi.fn();
vi.mock("next/navigation", () => ({ redirect: (to: string) => redirectMock(to), notFound: () => notFoundMock(), useRouter: () => ({ refresh: () => undefined, push: () => undefined }) }));
vi.mock("next/cache", () => ({ revalidatePath: () => undefined }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => requireUser() }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
vi.mock("@/lib/packs/read", () => ({ readPackCached: (...a: unknown[]) => readPack(...a) }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: (...a: unknown[]) => fetchTenant(...a), apiRequest: (...a: unknown[]) => request(...a) }));
vi.mock("@/components/v2/app/sell/LazyWork", () => ({ loadWork: async () => undefined, LazyWork: () => null }));
vi.mock("@/components/v2/app/sell/LazySection", async () => ({ SellSection: (await import("@/components/v2/app/sell/SellSection")).SellSection }));

import Page from "./page";

const T = "22222222-2222-2222-2222-222222222222";
const props = (search: Record<string, string> = {}) => ({ params: Promise.resolve({ tenantId: T }), searchParams: Promise.resolve(search) }) as never;
const draw = async (search: Record<string, string> = {}) => {
  const el = await Page(props(search));
  await act(async () => void render(el));
};
beforeEach(() => {
  vi.resetAllMocks();
  redirectMock.mockImplementation((to: string) => {
    throw new RedirectError(to);
  });
  notFoundMock.mockImplementation((): never => {
    throw new NotFoundSignal();
  });
  requireUser.mockResolvedValue({ id: "u", email: "e@example.test", accessToken: "tok" });
  fetchTenant.mockResolvedValue({ id: T, name: "Acme", slug: "acme", role: "owner" });
  readPack.mockResolvedValue(workspacePack("textiles"));
});
afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});

describe("the What you sell page", () => {
  it("the starter lists are offered to every business type the database has starters for (the words are generic), and to no other", async () => {
    vi.stubEnv("JOBS", "1");
    vi.stubEnv("WHAT_YOU_SELL_LISTS", "1");
    request.mockImplementation(async (path: string) => (path.includes("/catalogue/items") ? pageJson([]) : path.includes("lists") ? { lists: [], max_lists: 10 } : { style: "properties", items: [], next_cursor: null }));
    await draw();
    expect(screen.getByRole("button", { name: "Add my starter lists" })).toBeInTheDocument();
    cleanup();
    readPack.mockResolvedValue(workspacePack("real_estate"));
    await draw();
    expect(screen.getByRole("button", { name: "Add my starter lists" })).toBeInTheDocument(); // another type with starters in the database is offered them too
    cleanup();
    readPack.mockResolvedValue(workspacePack("construction_materials"));
    await draw();
    expect(document.body).toHaveTextContent("Add a list"); // the lists are drawn: it is the offer alone that is gone
    expect(screen.queryByRole("button", { name: "Add my starter lists" })).toBeNull();
    expect(document.body).not.toHaveTextContent("textile shop");
  });
  describe("simpler (owner's walkthrough, 23 Dec)", () => {
    const list = (n: number, over: Record<string, unknown> = {}) => ({ id: `33333333-3333-4333-8333-${String(n).padStart(12, "0")}`, name: `List ${n}`, kind: "products", is_main: false, row_count: 3, columns: [], ...over });
    const CATALOGUE = list(90, { name: "Sarees (catalogue)", builtin: "catalogue", edit_in: "catalogue" });
    const SERVICES = list(91, { name: "Services", kind: "services", builtin: "services", edit_in: "what_you_sell" });
    const QUOTE = list(92, { name: "Quote price list", builtin: "quote", edit_in: "price_list" });
    const shop = (items: Record<string, unknown>[] | undefined, lists: unknown[]) => {
      vi.stubEnv("JOBS", "1");
      vi.stubEnv("CONNECT_V2_SCREENS", "1");
      vi.stubEnv("WHAT_YOU_SELL_LISTS", "1");
      request.mockImplementation(async (path: string) => (path.includes("/catalogue/items") ? pageJson(items) : { lists, max_lists: 10 }));
    };
    const starters = () => screen.queryByRole("button", { name: "Add my starter lists" });
    const at = (part: string) => document.querySelector(`[data-part="${part}"]`) as HTMLElement;

    it("the three easy ways come first, then what the shop sells, then its lists; no second import link on the page", async () => {
      shop(undefined, [list(1)]);
      await draw();
      const follows = (a: HTMLElement, b: HTMLElement) => Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
      expect(follows(at("fill"), at("list"))).toBe(true);
      expect(follows(at("list"), at("lists"))).toBe(true);
      expect(screen.queryByText("Import price list (CSV)")).toBeNull();
      expect(screen.getByRole("link", { name: "Open the price list for quotes" })).toHaveAttribute("href", `/app/tenants/${T}/price-list`);
    });
    it("starter lists only for a shop with no products and no lists, and only for who may add them", async () => {
      shop(undefined, []);
      await draw();
      expect(starters()).toBeNull(); // it has products
      cleanup();
      shop([], [list(1)]);
      await draw();
      expect(starters()).toBeNull(); // it has a list
      cleanup();
      shop([], [QUOTE]);
      await draw();
      expect(starters()).toBeNull(); // it has a price list for quotes
      cleanup();
      shop([], []);
      await draw();
      expect(starters()).toBeInTheDocument();
      cleanup();
      fetchTenant.mockResolvedValue({ id: T, name: "Acme", slug: "acme", role: "sales" });
      await draw();
      expect(starters()).toBeNull();
      expect(at("lists")).toBeNull(); // nothing to read, nothing to add: no empty heading
      expect(at("empty")).toBeInTheDocument();
    });
    it("each product shows once: the catalogue's card is not drawn under the product list; every other saved list stays", async () => {
      shop(undefined, [CATALOGUE, SERVICES, QUOTE, list(1)]);
      await draw();
      expect([...document.querySelectorAll("[data-list] b")].map((b) => b.textContent)).toEqual(["Services", "Quote price list", "List 1"]);
      expect(screen.getByRole("link", { name: "Open the full list" })).toHaveAttribute("href", `/app/tenants/${T}/catalogue`);
    });
    it("when the products could not be read, the catalogue's card stays as the way to them", async () => {
      shop(undefined, []);
      request.mockImplementation(async (path: string) => {
        if (path.includes("/catalogue/items")) throw new ApiRequestError(500, "internal", "no");
        return { lists: [CATALOGUE], max_lists: 10 };
      });
      await draw();
      expect(at("unread")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /Sarees \(catalogue\)/ })).toHaveAttribute("href", `/app/tenants/${T}/catalogue`);
      expect(starters()).toBeNull();
    });
  });
  it("JOBS off: the page is not there (404) and nothing is read", async () => {
    await expect(Page(props())).rejects.toBeInstanceOf(NotFoundSignal);
    expect(requireUser).not.toHaveBeenCalled();
  });
  it("a workspace id that is not one is a 404; a rejected session goes to sign-in", async () => {
    vi.stubEnv("JOBS", "mock");
    await expect(Page({ params: Promise.resolve({ tenantId: "x" }), searchParams: Promise.resolve({}) } as never)).rejects.toBeInstanceOf(NotFoundSignal);
    fetchTenant.mockRejectedValueOnce(new ApiAuthError());
    await expect(Page(props())).rejects.toBeInstanceOf(RedirectError);
  });
  it("test mode: the style follows the pack (a clinic: services) and ?style= shows another so all five can be seen", async () => {
    vi.stubEnv("JOBS", "mock");
    readPack.mockResolvedValue(workspacePack("clinic"));
    await draw();
    expect(screen.getByRole("heading", { name: /Services/ })).toBeInTheDocument();
    expect(screen.getByText(/Test mode: these are made-up examples/)).toBeInTheDocument();
    cleanup();
    await draw({ style: "courses" });
    expect(screen.getByRole("heading", { name: /Courses/ })).toBeInTheDocument();
  });
  it("a real workspace always gets its pack's style: ?style= is ignored, and the saree shop reads its catalogue with the person's token", async () => {
    vi.stubEnv("JOBS", "1");
    request.mockResolvedValue(pageJson());
    await draw({ style: "courses" });
    expect(screen.getByRole("heading", { name: /Products/ })).toBeInTheDocument();
    expect(request).toHaveBeenCalledWith(expect.stringContaining("/catalogue/items"), "tok");
    expect(screen.queryByText(/Test mode/)).toBeNull();
    expect(screen.getByRole("link", { name: "Open the full list" })).toHaveAttribute("href", `/app/tenants/${T}/catalogue`);
    expect(screen.getByRole("link", { name: "Open the price list for quotes" })).toHaveAttribute("href", `/app/tenants/${T}/price-list`);
  });
  it("Sales and Viewer do not ask for the switched-off items; a list cut at 200 says how many are shown", async () => {
    vi.stubEnv("JOBS", "1");
    fetchTenant.mockResolvedValue({ id: T, name: "Acme", slug: "acme", role: "viewer" });
    request.mockResolvedValue(pageJson());
    await draw();
    expect(request.mock.calls[0][0]).not.toContain("include_inactive");
    expect(document.querySelector('[data-part="cut"]')).toBeNull();
    cleanup();
    fetchTenant.mockResolvedValue({ id: T, name: "Acme", slug: "acme", role: "owner" });
    const row = (n: number) => summaryJson({ id: `c27a36f2-ef14-5f33-b10f-${String(n).padStart(12, "0")}` });
    request.mockReset();
    for (let p = 0; p < 4; p++) request.mockResolvedValueOnce(pageJson(Array.from({ length: 50 }, (_, i) => row(p * 50 + i)), `c${p}`));
    await draw();
    expect(request.mock.calls[0][0]).toContain("include_inactive=true");
    expect(document.querySelector('[data-part="cut"]')).toHaveTextContent("Showing the first 200 items. See all of them on the full list.");
  });
  it("a business whose route answers 404 (not there yet) is told so in one sentence (never an empty guess); any other refusal is 'could not read'", async () => {
    vi.stubEnv("JOBS", "1");
    readPack.mockResolvedValue(workspacePack("real_estate"));
    request.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "no"));
    await draw();
    expect(screen.getByText(/not ready for your kind of business yet/)).toBeInTheDocument();
    expect(request).toHaveBeenCalledWith(`/v1/tenants/${T}/what-you-sell?style=properties&limit=50`, "tok");
    cleanup();
    request.mockRejectedValueOnce(new ApiRequestError(403, "forbidden", "no"));
    await draw();
    expect(screen.queryByText(/not ready for your kind of business yet/)).toBeNull();
    expect(screen.getByText(/could not read your list/)).toBeInTheDocument();
  });
  it("a real clinic reads its services from the route, and the pack answer's sell_style wins over the web's map", async () => {
    vi.stubEnv("JOBS", "1");
    readPack.mockResolvedValue(workspacePack("clinic"));
    request.mockResolvedValueOnce({ style: "services", items: [{ id: "5e110002-0000-4000-8000-000000000001", name: "Consultation", minutes: 15, price_paise: 30_000, price_from: false, booking: "any_day", place: null }], next_cursor: null });
    await draw();
    expect(screen.getByText("Consultation")).toBeInTheDocument();
    expect(screen.queryByText(/Test mode/)).toBeNull();
    cleanup();
    readPack.mockResolvedValue({ ...workspacePack("clinic"), sellStyle: "courses" });
    request.mockResolvedValueOnce({ style: "courses", items: [], next_cursor: null });
    await draw();
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/what-you-sell?style=courses&limit=50`, "tok");
    expect(screen.getByRole("heading", { name: /Courses/ })).toBeInTheDocument();
  });
  it("Owner and Admin get the three ways to fill it; Sales and Viewer read", async () => {
    vi.stubEnv("JOBS", "mock");
    await draw();
    expect(screen.getByText("Take photos")).toBeInTheDocument();
    cleanup();
    fetchTenant.mockResolvedValue({ id: T, name: "Acme", slug: "acme", role: "sales" });
    await draw();
    expect(screen.queryByText("Take photos")).toBeNull();
    expect(screen.getByText("Kanjivaram silk saree")).toBeInTheDocument();
  });
});
