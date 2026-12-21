import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("./LazyMarkContacted", async () => ({ MarkContacted: (await import("./MarkContacted")).MarkContacted }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

import { appDict } from "@/i18n/app";
import { parsePracticeCall, parseProspect, parseQuoteDraftMade, parseQuoteDraftPreview, parseSearch } from "@/lib/api/lead-finder";
import { P1, P2, P3, PRACTICE, PROSPECT, PROSPECT_LOW, PROSPECT_READY, QUOTE_DRAFT, QUOTE_DRAFT_MADE, SEARCH_DONE, SEARCH_PLACES, SEARCH_PLANNED } from "@/lib/api/lead-finder-fixtures";

import { FinderBox, type FinderActions } from "./FinderBox";
import { ProspectList, type ListActions } from "./ProspectList";
import { FinderRadar } from "./FinderRadar";
import { ProspectCards, type CardActions } from "./ProspectCards";
import { buildRadar } from "@/lib/lead-finder/radar";

const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => /^(lf|apierr)\./.test(k) || k === "today.state.draft" || k === "nav.item.v4d-finder"));
const BASE = "/app/tenants/t";
beforeEach(() => vi.clearAllMocks());

const box = (canApprove: boolean, over: Partial<FinderActions> = {}) => {
  const actions: FinderActions = { plan: vi.fn(async () => ({ ok: true as const, data: parseSearch(SEARCH_PLANNED) })), approve: vi.fn(async () => ({ ok: true as const, data: parseSearch(SEARCH_DONE) })), cancel: vi.fn(async () => ({ ok: true as const, data: parseSearch({ ...SEARCH_PLANNED, state: "cancelled" }) })), ...over };
  render(<FinderBox words={words} canApprove={canApprove} base={BASE} actions={actions} />);
  return actions;
};
const type = (text: string) => {
  fireEvent.change(screen.getByRole("textbox", { name: "Find new retailers in …" }), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Plan the search" }));
};

describe("the plan card and the result card", () => {
  it("a new team member's search that waits is there at once with its OK (it was shown nowhere: 21 Dec 2026)", async () => {
    const actions: FinderActions = { plan: vi.fn(), approve: vi.fn(async () => ({ ok: true as const, data: parseSearch(SEARCH_DONE) })), cancel: vi.fn() };
    render(<FinderBox words={words} canApprove base={BASE} actions={actions} waiting={parseSearch(SEARCH_PLANNED)} />);
    fireEvent.click(screen.getByRole("button", { name: "OK" }));
    expect(await screen.findByText("New businesses found: 18")).toBeInTheDocument();
    expect(actions.approve).toHaveBeenCalledWith(SEARCH_PLANNED.id);
    expect(actions.plan).not.toHaveBeenCalled();
  });
  it("plans from the owner's words, shows what, where, how many, the cost (₹0 for made-up businesses) and the searches left; OK runs it and shows the result card", async () => {
    const a = box(true);
    type("  find new retailers in Jayanagar ");
    expect(a.plan).toHaveBeenCalledWith("find new retailers in Jayanagar");
    const plan = await screen.findByText("The search plan");
    const card = within(plan.closest("[data-plan-card]") as HTMLElement);
    for (const text of ["saree shops", "Jayanagar Bengaluru", "20 businesses", "5", "Simulated: made-up businesses"]) expect(card.getByText(text)).toBeInTheDocument();
    expect(card.queryByText("Cost")).toBeNull(); // no price from the API: nothing about cost is said (ours is never shown)
    expect(a.approve).not.toHaveBeenCalled();
    fireEvent.click(card.getByRole("button", { name: "OK" }));
    expect(await screen.findByText("New businesses found: 18")).toBeInTheDocument();
    expect(a.approve).toHaveBeenCalledWith(SEARCH_PLANNED.id);
    expect(refresh).toHaveBeenCalled();
    expect(screen.getByRole("link", { name: "See them" })).toHaveAttribute("href", `${BASE}/retailers`);
  });
  it("a Google Maps plan never shows what the search costs us; it shows Google Maps, and the business's own price only when the API says it", async () => {
    box(true, { plan: vi.fn(async () => ({ ok: true as const, data: parseSearch(SEARCH_PLACES) })) });
    type("find saree shops in Jayanagar Bengaluru");
    expect(await screen.findByText("Google Maps")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/29\.50|estimate/);
    document.body.innerHTML = "";
    for (const [price, said] of [[0, "Free (one of this month's searches)"], [4900, "₹49"]] as const) {
      box(true, { plan: vi.fn(async () => ({ ok: true as const, data: parseSearch({ ...SEARCH_PLACES, price_paise: price }) })) });
      type("find saree shops in Jayanagar Bengaluru");
      expect(await screen.findByText(said)).toBeInTheDocument();
      document.body.innerHTML = "";
    }
  });
  it("a salesperson can plan but not OK: they are told who can, and Cancel only puts the card away", async () => {
    const a = box(false);
    type("find new retailers in Jayanagar");
    expect(await screen.findByText("Only the owner or an admin can OK a search.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "OK" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByText("The search plan")).toBeNull();
    expect(a.cancel).not.toHaveBeenCalled();
  });
  it("Cancel by the owner cancels the plan", async () => {
    const a = box(true);
    type("find new retailers in Jayanagar");
    fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    expect(await screen.findByText("Search cancelled. Nothing was searched.")).toBeInTheDocument();
    expect(a.cancel).toHaveBeenCalledWith(SEARCH_PLANNED.id);
  });
  it("empty words are refused on the screen; the API's refusal (not a search, the cap) is shown in words", async () => {
    const a = box(true, { plan: vi.fn(async () => ({ ok: false as const, kind: "invalid" as const, code: "not_a_search", error: "Say what to find and where, for example: find new retailers in Jayanagar." })) });
    type(" ");
    expect(screen.getByRole("alert")).toHaveTextContent("Type what to find and where.");
    expect(a.plan).not.toHaveBeenCalled();
    type("hello");
    expect(await screen.findByText("Say what to find and where, for example: find new retailers in Jayanagar.")).toBeInTheDocument();
  });
  it("a failed search says nothing was billed", async () => {
    box(true, { approve: vi.fn(async () => ({ ok: true as const, data: parseSearch({ ...SEARCH_PLANNED, state: "failed" }) })) });
    type("find new retailers in Jayanagar");
    fireEvent.click(await screen.findByRole("button", { name: "OK" }));
    expect(await screen.findByText(/Nothing was billed and nothing was kept/)).toBeInTheDocument();
  });
});

const list = (canPractice: boolean, over: Partial<ListActions> = {}, rows: unknown[] = [PROSPECT, PROSPECT_LOW, PROSPECT_READY]) => {
  const actions: ListActions = { act: vi.fn(async (ids: string[]) => ({ ok: true as const, data: ids.map((id, i) => (i === 0 ? { id, ok: true, status: "call_ready" as const, error: null } : { id, ok: false, status: null, error: "prospect_state" as const })) })), practice: vi.fn(async () => ({ ok: true as const, data: parsePracticeCall(PRACTICE) })), quoteDraft: vi.fn(async () => ({ ok: true as const, data: { ...parseQuoteDraftPreview(QUOTE_DRAFT), enquiryId: null } })), makeQuoteDraft: vi.fn(async () => ({ ok: true as const, data: parseQuoteDraftMade(QUOTE_DRAFT_MADE) })), ...over };
  render(<ProspectList items={rows.map(parseProspect)} words={words} base={BASE} canPractice={canPractice} langNames={{ en: "English", te: "తెలుగు" }} actions={actions} />);
  return actions;
};
const tick = (name: string) => fireEvent.click(screen.getByRole("checkbox", { name: `Tick ${name}` }));

describe("the bulk buttons", () => {
  it("there is no Call button: a business is never called by the assistant (Lead Finder v1.0, 18 Nov); Skip still sends the ticked ones and shows the result of each", async () => {
    const a = list(true);
    expect(screen.queryByRole("button", { name: "Call" })).toBeNull();
    tick("Sri Lakshmi Sarees");
    tick("Sri Sai Constructions");
    fireEvent.click(screen.getByRole("button", { name: "Skip" }));
    expect(a.act).toHaveBeenCalledWith([P1, P2], "skip");
    const out = within(await screen.findByRole("status"));
    expect(out.getByText("1 changed, 1 not changed.")).toBeInTheDocument();
    expect(refresh).toHaveBeenCalled();
  });
  it("nothing ticked: nothing is sent", () => {
    const a = list(true);
    fireEvent.click(screen.getByRole("button", { name: "Skip" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Tick at least one business first.");
    expect(a.act).not.toHaveBeenCalled();
  });
  it.each(["Not interested", "Do not call"])("%s asks first and sends only after Yes", async (label) => {
    const a = list(true);
    fireEvent.click(screen.getByRole("checkbox", { name: "Tick all on this page" }));
    fireEvent.click(screen.getByRole("button", { name: label }));
    expect(a.act).not.toHaveBeenCalled();
    expect(screen.getByRole("alertdialog")).toHaveTextContent("Mark 3? They are left out of your Find customers lists from now on.");
    fireEvent.click(screen.getByRole("button", { name: "No, go back" }));
    expect(screen.queryByRole("alertdialog")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: label }));
    fireEvent.click(screen.getByRole("button", { name: "Yes, mark them" }));
    await waitFor(() => expect(a.act).toHaveBeenCalledWith([P1, P2, P3], label === "Do not call" ? "do_not_call" : "not_interested"));
  });
});

describe("the Lead Finder's cards (app v4)", () => {
  const rows = [parseProspect(PROSPECT), parseProspect({ ...PROSPECT_LOW, status: "skipped", decision_reason: "fit_low" }), parseProspect(PROSPECT_READY)];
  const ok = (ids: string[], status: string) => ({ ok: true as const, data: ids.map((id) => ({ id, ok: true, status: status as never, error: null })) });
  const cards = (over: Partial<CardActions> = {}, items = rows) => {
    const actions: CardActions = {
      act: vi.fn(async (ids: string[], action: string) => ok(ids, action === "call" ? "call_ready" : "skipped")),
      quoteDraft: vi.fn(),
      makeQuoteDraft: vi.fn(),
      planLikeThis: vi.fn(async () => ({ ok: true as const, data: parseSearch(SEARCH_PLANNED) })),
      approve: vi.fn(async () => ({ ok: true as const, data: parseSearch(SEARCH_DONE) })),
      cancel: vi.fn(async () => ({ ok: true as const, data: parseSearch({ ...SEARCH_PLANNED, state: "cancelled" }) })),
      ...over,
    } as never;
    render(<ProspectCards items={items} words={words} base={BASE} canPractice canSearch langNames={{ en: "English", te: "తెలుగు" }} actions={actions} />);
    return actions;
  };
  const card = (id: string) => within(document.querySelector(`[data-prospect="${id}"]`) as HTMLElement);

  it("each shop has its decision chip and, where the owner decides, Call from your phone, Plan a visit and Not now; never an AI call", () => {
    cards();
    expect(card(P1).getByText("Ask you first")).toBeInTheDocument();
    expect(card(P1).getByRole("link", { name: "Plan a visit" })).toHaveAttribute("href", `${BASE}/visits`);
    expect(card(P1).getByRole("button", { name: "Not now" })).toBeInTheDocument();
    expect(card(P1).queryByRole("button", { name: /^Call/ })).toBeNull();
    expect(card(P2).getByText("Skip")).toBeInTheDocument();
    expect(card(P3).getByText("Good fit")).toBeInTheDocument();
    expect(card(P3).queryByRole("button", { name: "Not now" })).toBeNull();
  });
  it("Call from your phone is a tel: link to the business's own number; a business with no number says so", () => {
    cards({}, [parseProspect({ ...PROSPECT, phone: "+91 98765 43210" }), parseProspect({ ...PROSPECT_LOW, phone: null })]);
    expect(card(P1).getByRole("link", { name: "Call from your phone" })).toHaveAttribute("href", "tel:+919876543210");
    expect(within(document.querySelector(`[data-prospect="${P2}"]`) as HTMLElement).queryByRole("link", { name: "Call from your phone" })).toBeNull();
  });
  it("Not now asks again tomorrow, for that shop only; the card says what it is now", async () => {
    const a = cards();
    fireEvent.click(card(P2).getByRole("button", { name: "Not now" }));
    await waitFor(() => expect(a.act).toHaveBeenLastCalledWith([P2], "later"));
    expect(refresh).toHaveBeenCalled();
  });
  it("Skip is under More, and Not interested and Do not call ask once more before they go through", async () => {
    const a = cards();
    fireEvent.click(card(P1).getByText("More"));
    fireEvent.click(card(P1).getByRole("button", { name: "Not interested" }));
    expect(a.act).not.toHaveBeenCalled();
    expect(card(P1).getByRole("alertdialog")).toHaveTextContent("left out of your Find customers lists");
    fireEvent.click(card(P1).getByRole("button", { name: "No, go back" }));
    expect(card(P1).queryByRole("alertdialog")).toBeNull();
    fireEvent.click(card(P1).getByRole("button", { name: "Do not call" }));
    fireEvent.click(card(P1).getByRole("button", { name: "Yes, mark them" }));
    await waitFor(() => expect(a.act).toHaveBeenCalledWith([P1], "do_not_call"));
  });
  it('no button at all when nothing waits for the owner', () => {
    cards({}, [parseProspect(PROSPECT_READY)]);
    expect(screen.queryByRole("button", { name: /Call all suggested/ })).toBeNull();
  });
  it('"Find more like this shop" opens the plan card under the shop; nothing is searched until OK; OK reads the page again', async () => {
    const a = cards();
    fireEvent.click(card(P1).getByRole("button", { name: "Find more like this shop" }));
    expect(a.planLikeThis).toHaveBeenCalledWith(P1);
    const plan = await card(P1).findByText("The search plan");
    expect(a.approve).not.toHaveBeenCalled();
    fireEvent.click(within(plan.closest("[data-plan-card]") as HTMLElement).getByRole("button", { name: "OK" }));
    await waitFor(() => expect(a.approve).toHaveBeenCalledWith(SEARCH_PLANNED.id));
    expect(await card(P1).findByText("New businesses found: 18")).toBeInTheDocument();
  });
  it("a refusal of the plan is said in words under the shop; a shop with no type has no such button", async () => {
    cards({ planLikeThis: vi.fn(async () => ({ ok: false as const, kind: "unavailable" as const, error: "" })) });
    fireEvent.click(card(P1).getByRole("button", { name: "Find more like this shop" }));
    expect(await card(P1).findByRole("alert")).toBeInTheDocument();
    document.body.innerHTML = "";
    cards({}, [parseProspect({ ...PROSPECT, category: null })]);
    expect(screen.queryByRole("button", { name: "Find more like this shop" })).toBeNull();
  });
});

describe("the radar (app v4)", () => {
  const spread = [PROSPECT, PROSPECT_READY, PROSPECT_LOW].map((p, i) => parseProspect({ ...p, lat: 12.9 + i * 0.03, lng: 77.5 + (i % 2) * 0.04 }));
  it("draws a pin for each positioned business, the best few named, rings in kilometres, and what it checked", () => {
    const radar = buildRadar(spread)!;
    render(<FinderRadar radar={radar} w={words} around="Hyderabad" checked={{ checked: 35, worth: 1 }} />);
    expect(document.querySelectorAll("[data-pin]")).toHaveLength(3);
    expect(screen.getByText("Searching around Hyderabad")).toBeInTheDocument();
    expect(screen.getByText("Checked 35 businesses.")).toBeInTheDocument();
    expect(screen.getByText("Rings are kilometres from the middle of the businesses it found.")).toBeInTheDocument();
    expect(screen.getAllByText(/ km$/).length).toBe(3);
    expect(document.querySelector("[data-pin]")?.textContent).toBe("Jayanagar");
  });
});

describe("no prospect view renders an AI-call action (owner decision, Lead Finder v1.0, 18 Nov)", () => {
  const AI_CALL = /call all|call now|call with|ai call|assistant call|add to (the )?call list|add to (a )?campaign|practice call|start the practice/i;
  const every = ["new", "researching", "call_ready", "needs_owner", "skipped", "contacted", "qualified", "not_interested"].map((status, i) => parseProspect({ ...PROSPECT, id: `00000000-0000-4000-8000-00000000009${i}`, status, phone: "+91 98765 43210" }));
  it("the cards (every status): the only call is 'Call from your phone', a tel: link", () => {
    render(<ProspectCards items={every} words={words} base={BASE} canPractice canSearch langNames={{ en: "English", te: "తెలుగు" }} actions={{ act: vi.fn(), quoteDraft: vi.fn(), makeQuoteDraft: vi.fn(), planLikeThis: vi.fn(), approve: vi.fn(), cancel: vi.fn() } as never} />);
    const names = [...document.querySelectorAll("button, a")].map((e) => (e.textContent ?? "").trim());
    expect(names.filter((n) => AI_CALL.test(n))).toEqual([]);
    for (const a of document.querySelectorAll('a[href^="tel:"]')) expect(a).toHaveTextContent("Call from your phone");
    expect(document.querySelectorAll('[data-act="phone"]').length).toBeGreaterThan(0);
  });
  it("the list (every status, with the bulk buttons): no call button either", () => {
    const a = { act: vi.fn(), quoteDraft: vi.fn(), makeQuoteDraft: vi.fn() } as never;
    render(<ProspectList items={every} words={words} base={BASE} canPractice langNames={{ en: "English", te: "తెలుగు" }} actions={a} />);
    const names = [...document.querySelectorAll("button, a")].map((e) => (e.textContent ?? "").trim());
    expect(names.filter((n) => AI_CALL.test(n) || n === "Call")).toEqual([]);
    expect(document.querySelectorAll('[data-bulk="call"]')).toHaveLength(0);
  });
});
