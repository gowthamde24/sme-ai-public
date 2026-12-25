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
    /** The business type as a workspace has it that is still on the version from before the photo items (25 Dec): no catalogue, everything in its own lists. */
    const listsOnly = (type: string) => { const p = workspacePack(type); return { ...p, modules: p.modules.filter((m) => m !== "catalogue" && m !== "photo_items") }; };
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
    it("the products card never says 'Nothing here yet' while the shop's own lists hold items: only lists, only catalogue, both, neither", async () => {
      shop([], [list(1, { row_count: 19 }), list(2, { row_count: 0 })]);
      await draw();
      expect(at("in-lists")).toHaveTextContent("Your lists: 19 items");
      expect(at("list")).not.toHaveTextContent(/Nothing here yet|Products ?0/);
      expect(at("empty")).toBeNull();
      for (const own of [[], [list(1)]]) {
        cleanup();
        shop(undefined, own);
        await draw();
        expect(at("in-lists")).toBeNull();
        expect(document.querySelector("[data-entry]")).not.toBeNull();
      }
      cleanup();
      shop([], [list(1, { row_count: 0 }), SERVICES]); // a list with nothing in it, and a built-in store: not items of the shop's own lists
      await draw();
      expect(at("in-lists")).toBeNull();
      expect(at("empty")).toHaveTextContent("Nothing here yet");
    });
    it("each product shows once: the catalogue's card is not drawn under the product list; every other saved list stays", async () => {
      shop(undefined, [CATALOGUE, SERVICES, QUOTE, list(1)]);
      await draw();
      expect([...document.querySelectorAll("[data-list] b")].map((b) => b.textContent)).toEqual(["Services", "Price list for quotes", "List 1"]);
      expect(screen.getByRole("link", { name: "Open the full list" })).toHaveAttribute("href", `/app/tenants/${T}/catalogue`);
    });
    it("every shop works: a type without the catalogue gets the three ways and its own lists, never 'not ready', and nothing that is switched off for it (hardware, jewellery, a bakery)", async () => {
      for (const type of ["hardware_paint", "jewellery", "bakery_sweets"]) {
        shop([], []);
        readPack.mockResolvedValue(listsOnly(type));
        await draw();
        expect([...at("fill").querySelectorAll("button[data-way]")].map((b) => b.getAttribute("data-way")), type).toEqual(["say", "photos", "sheet"]); // buttons that open the sheet, not links to pages this type does not have
        expect(starters(), type).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Add a list" })).toBeInTheDocument();
        expect(document.body).not.toHaveTextContent(/not ready|could not|saree|silk|fabric/i);
        expect(document.querySelector('a[href*="/catalogue"], a[href*="/price-list"]'), type).toBeNull();
        expect(request.mock.calls.some(([p]) => String(p).includes("/catalogue/items"))).toBe(false);
        cleanup();
        shop([], [list(1, { name: "Paints" })]);
        await draw();
        expect(at("fill")).toBeInTheDocument();
        expect(starters(), type).toBeNull();
        expect(screen.getByRole("link", { name: /Paints/ })).toHaveAttribute("href", expect.stringContaining("/what-you-sell/lists/"));
        cleanup();
      }
    });
    it("Viewer: reads the lists, adds nothing; with nothing saved one sentence says so", async () => {
      shop([], [list(1, { name: "Paints" }), SERVICES]);
      readPack.mockResolvedValue(listsOnly("hardware_paint"));
      fetchTenant.mockResolvedValue({ id: T, name: "Acme", slug: "acme", role: "viewer" });
      await draw();
      expect(at("fill")).toBeNull();
      expect(screen.queryByRole("link", { name: "Add a list" })).toBeNull();
      expect(screen.getByRole("link", { name: /Paints/ })).toBeInTheDocument();
      expect(document.body).not.toHaveTextContent(/edit/i);
      cleanup();
      shop([], []);
      await draw();
      expect(at("nothing")).toHaveTextContent("Nothing is saved here yet.");
      expect(at("lists")).toBeNull();
    });
    it("services saved before the shop changed its type open from their card and can be changed; a style with nothing saved is ignored", async () => {
      shop([], [SERVICES]);
      const lists = request.getMockImplementation() as (p: string) => Promise<unknown>;
      request.mockImplementation(async (path: string) => (path.includes("/what-you-sell?style=services") ? { style: "services", items: [{ id: "5e110002-0000-4000-8000-000000000001", name: "Consultation", minutes: 15, price_paise: 30_000, price_from: false, booking: "any_day", place: null }], next_cursor: null } : lists(path)));
      readPack.mockResolvedValue(listsOnly("hardware_paint"));
      await draw();
      expect(screen.getByRole("link", { name: /Services.*Open and edit/ })).toHaveAttribute("href", `/app/tenants/${T}/what-you-sell?style=services`);
      cleanup();
      await draw({ style: "services" });
      expect(screen.getByRole("button", { name: /Consultation/ })).toBeInTheDocument();
      expect(document.querySelector("[data-list]")).toBeNull(); // shown above, so not once more as a card
      expect(at("back-to-own").querySelector("a")).toHaveAttribute("href", `/app/tenants/${T}/what-you-sell`);
      cleanup();
      await draw({ style: "courses" });
      expect(at("own-lists")).toBeInTheDocument();
      expect(screen.queryByRole("heading", { name: /Courses/ })).toBeNull();
    });
    it("the business type cannot be read: said in one sentence with Try again; Owner and Admin keep the price list; the lists stay; nothing is guessed", async () => {
      shop([], [CATALOGUE, QUOTE, list(1)]);
      readPack.mockResolvedValue(null);
      await draw();
      expect(at("packfail")).toHaveTextContent("Could not be read just now. Try again.");
      expect(screen.getByRole("link", { name: "Try again." })).toHaveAttribute("href", `/app/tenants/${T}/what-you-sell`);
      expect(screen.getByRole("link", { name: "Open the price list for quotes" })).toHaveAttribute("href", `/app/tenants/${T}/price-list`);
      expect(document.querySelectorAll("[data-list]")).toHaveLength(3);
      expect(at("fill")).toBeNull();
      expect(starters()).toBeNull();
      cleanup();
      fetchTenant.mockResolvedValue({ id: T, name: "Acme", slug: "acme", role: "viewer" });
      await draw();
      expect(screen.queryByRole("link", { name: "Open the price list for quotes" })).toBeNull();
    });
    it("the lists cannot be read: the page says so and stays whole; a shop that keeps everything in lists is not offered a new start", async () => {
      const fail = () => request.mockImplementation(async (path: string) => {
        if (path.includes("/catalogue/items")) return pageJson();
        throw new ApiRequestError(500, "internal", "no");
      });
      shop(undefined, []);
      fail();
      await draw();
      expect(at("lists-unread")).toHaveTextContent("Your lists could not be read just now.");
      expect(at("fill")).toBeInTheDocument();
      cleanup();
      readPack.mockResolvedValue(listsOnly("jewellery"));
      await draw();
      expect(at("lists-unread")).toBeInTheDocument();
      expect(at("fill")).toBeNull();
      expect(starters()).toBeNull();
      expect(document.body).not.toHaveTextContent(/not ready/);
    });
    it("a shop that shows items with photos: its own items first, 'Take photos' opens its form, the starter lists and its own lists stay, and no word about sarees", async () => {
      for (const type of ["hardware_paint", "jewellery", "bakery_sweets", "restaurant", "furniture"]) {
        shop([], []);
        readPack.mockResolvedValue(workspacePack(type));
        await draw();
        expect([...at("fill").querySelectorAll("[data-way]")].map((b) => b.getAttribute("data-way")), type).toEqual(["say", "photos", "sheet"]);
        expect(at("fill").querySelector('a[data-way="photos"]'), type).toHaveAttribute("href", `/app/tenants/${T}/catalogue/new`);
        expect(starters(), type).toBeInTheDocument();
        expect(document.body).not.toHaveTextContent(/not ready|could not|saree|silk|fabric/i);
        cleanup();
        shop([summaryJson({ item_kind: "product", name: "Teak bed", description: "Queen size", fabric: null, fabric_label: null, colours: [], occasions: [] })], [list(1, { name: "Paints" })]);
        await draw();
        expect(document.querySelector("[data-entry]"), type).toHaveTextContent(/Teak bed.*Queen size/);
        expect(document.body).not.toHaveTextContent(/0 colour/);
        expect(screen.getByRole("link", { name: /Paints/ })).toBeInTheDocument();
        cleanup();
      }
    });
    it("a real estate office keeps its property list and gets the way to its properties with photos", async () => {
      shop([], []);
      const lists = request.getMockImplementation() as (p: string) => Promise<unknown>;
      request.mockImplementation(async (path: string) => (path.includes("/what-you-sell?") ? { style: "properties", items: [], next_cursor: null } : lists(path)));
      readPack.mockResolvedValue(workspacePack("real_estate"));
      await draw();
      expect(screen.getByRole("link", { name: "Open the items with photos" })).toHaveAttribute("href", `/app/tenants/${T}/catalogue`);
    });
    it("a wholesale shop with a price list for quotes saved earlier: the card stays, and nothing leads to a page that is switched off for it", async () => {
      shop([], [QUOTE]);
      const lists = request.getMockImplementation() as (p: string) => Promise<unknown>;
      request.mockImplementation(async (path: string) => (path.includes("/what-you-sell?") ? { style: "pricelist", items: [], next_cursor: null } : lists(path)));
      readPack.mockResolvedValue(workspacePack("wholesale_b2b"));
      await draw();
      expect(document.querySelector(`[data-list="${QUOTE.id}"]`)).toHaveTextContent("Price list for quotes3 itemsSaved earlier");
      expect(document.querySelector('a[href$="/price-list"]')).toBeNull();
      expect(document.querySelector('[data-way="sheet"]')?.tagName).toBe("BUTTON");
      cleanup();
      const pack = workspacePack("wholesale_b2b");
      readPack.mockResolvedValue({ ...pack, modules: [...pack.modules, "quotes"] }); // a wholesale shop that quotes
      await draw();
      expect(document.querySelector(`a[data-list="${QUOTE.id}"]`)).toHaveAttribute("href", `/app/tenants/${T}/price-list`);
      expect(document.querySelector('a[data-way="sheet"]')).toHaveAttribute("href", `/app/tenants/${T}/price-list`);
    });
    it("when the products could not be read, the catalogue's card stays as the way to them", async () => {
      shop(undefined, []);
      request.mockImplementation(async (path: string) => {
        if (path.includes("/catalogue/items")) throw new ApiRequestError(500, "internal", "no");
        return { lists: [CATALOGUE], max_lists: 10 };
      });
      await draw();
      expect(at("unread")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /Your products/ })).toHaveAttribute("href", `/app/tenants/${T}/catalogue`);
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
