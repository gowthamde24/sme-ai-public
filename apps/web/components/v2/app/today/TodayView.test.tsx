import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: () => undefined, push: () => undefined }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));
// the Ask box is a lazy chunk (next/dynamic): draw the box itself, always
vi.mock("./ask/LazyAskCard", async () => ({ AskCard: (await import("./ask/AskCard")).AskCard }));
// the older command bar is a lazy chunk (drawn only when the new design is off): draw it at once in a unit test
vi.mock("./LazyCommandBar", async () => ({ CommandBar: (await import("./CommandBar")).CommandBar }));

import { appT } from "@/i18n/app";

import { TodayView, dayLine } from "./TodayView";
import { NOW, call, classic, fakeActions, outbox, proposal, t } from "./today-test-kit";
import { NOTHING_TODAY, type Digest, type NeedsCard, type Role, type StoreToday, type StoreVisit, type TodayData } from "./types";

const READY: Digest = { state: "ready", sent: 6, held: 1, lines: [{ kind: "reply_to_inbound", n: 6 }, { kind: "quiet", n: 1, time: "9 am" }] };
const TEAM: TodayData["team"] = [
  { agent: "main", state: "idle", job: "Answers.", last_event: null },
  { agent: "lead_finder", state: "not_available", job: "Finds new businesses.", last_event: null },
  { agent: "researcher", state: "working", job: "Reads public pages.", last_event: null },
  { agent: "requirement_analyst", state: "switched_off", job: "Reads an enquiry.", last_event: null },
  { agent: "quote_writer", state: "idle", job: "Prepares a quote.", last_event: { text: "Prepared quote 3", at: "2026-10-11T02:00:00Z" } },
  { agent: "followup_desk", state: "idle", job: "Drafts follow-ups.", last_event: null },
  { agent: "order_desk", state: "idle", job: "Keeps orders in order.", last_event: null },
];
const CARDS: NeedsCard[] = [outbox(), call(), classic()];
const ready = (visits: StoreVisit[], over: Partial<StoreToday> = {}): TodayData["store"] => ({ state: "ready", visits, slots: "unknown", nextFree: null, ...over });
const data = (over: Partial<TodayData> = {}): TodayData => ({ cards: { waiting: 3, money_held_paise: 0, orders_open: 0 }, needs: CARDS, recent: [], team: TEAM, deskTeam: null, store: null, week: null, sending: null, digest: Promise.resolve(READY), ...over });
const view = async (d: TodayData, { name = "Asha" as string | null, hour = 9, role = "owner" as Role, ...rest }: { name?: string | null; hour?: number; role?: Role; lang?: string; demo?: boolean; outboxHref?: string | null; calendarHref?: string | null; intro?: React.ReactNode; exampleLine?: React.ReactNode; hero?: React.ReactNode; v5?: boolean; outcomes?: React.ReactNode } = {}) => {
  const words = rest.lang && rest.lang !== "en" ? appT(rest.lang as "te") : null;
  // rendered inside an awaited act, so the parts that read a promise (use) settle before the test looks
  let out!: ReturnType<typeof render>;
  await act(async () => {
    out = render(<TodayView data={d} name={name} hour={hour} now={NOW} base="/app/tenants/T" t={words ? (k, v) => words(k as "frame.notyet", v) : t} role={role} actions={fakeActions()} {...rest} />);
  });
  return out;
};

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

describe("dayLine", () => {
  it("is the day in India, whatever zone the machine is in", () => {
    expect(dayLine(Date.parse("2026-10-11T05:00:00Z"), "en")).toBe("Sunday, 11 October");
    expect(dayLine(Date.parse("2026-10-10T19:00:00Z"), "en")).toBe("Sunday, 11 October"); // past midnight in India
  });
});

describe("Today: the header", () => {
  it("greets by the hour and by name, with the date", async () => {
    await view(data(), { name: "Asha", hour: 9 });
    expect(document.querySelector<HTMLElement>("[data-part=\"greeting\"]")!).toHaveTextContent("Good morning, Asha");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Today"); // the H1 is the menu's word (owner rule, 6 Nov); the greeting is the big line under it
    expect(screen.getByText("Sunday, 11 October")).toBeInTheDocument();
    cleanup();
    await view(data(), { name: null, hour: 14 });
    expect(document.querySelector<HTMLElement>("[data-part=\"greeting\"]")!).toHaveTextContent(/^Good afternoon$/);
    cleanup();
    await view(data(), { name: "Asha", hour: 20 });
    expect(document.querySelector<HTMLElement>("[data-part=\"greeting\"]")!).toHaveTextContent("Good evening, Asha");
  });
});

describe("Today: the command bar", () => {
  it("is a compact bar (not a card with a headline): one line to write in, with the chips, and no empty chat area", async () => {
    await view(data());
    const bar = document.querySelector('[data-part="command-bar"]') as HTMLElement;
    expect(bar).not.toBeNull();
    expect(bar.className).toContain("max-md:hidden"); // a phone has the floating orb instead
    expect(document.querySelector('[data-part="agent-owl"]')).toBeNull(); // the big assistant card is gone
    const ask = document.querySelector('[data-ask="live"]')!;
    expect(ask.closest('[data-part="command-bar"]')).not.toBeNull();
    const input = within(ask as HTMLElement).getByRole("textbox", { name: "Your question for your assistant" });
    expect(input).toHaveAttribute("placeholder", "Ask your assistant anything, in any language…");
    expect(document.querySelectorAll("input[type=text], input:not([type])")).toHaveLength(1); // exactly one input on the page
    expect(within(ask as HTMLElement).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["What needs me today?", "Who should I call first?", "How much customer money is held?"]);
    cleanup();
    await view(data(), { lang: "te" });
    const chips = within(document.querySelector('[data-ask="live"]') as HTMLElement).getAllByRole("listitem").map((li) => li.textContent);
    expect(chips).toEqual([appT("te")("ask.chip.needs"), appT("te")("ask.chip.call"), appT("te")("ask.chip.money")]); // the person's language, all three
  });
  it("the question line is a line, not a bar fixed to the screen", async () => {
    await view(data());
    const form = document.querySelector('[data-ask="live"] form')!;
    expect(form.className).not.toContain("fixed");
    expect(form.closest('[data-part="command-bar"]')).not.toBeNull();
    expect(document.querySelector('[data-screen="today"] form.fixed')).toBeNull();
  });
  it("is not drawn while your assistant is not built (Today never says 'Not available yet'), and says 'Switched off' when its switch is off", async () => {
    await view(data({ team: TEAM!.map((a) => (a.agent === "main" ? { ...a, state: "not_available" as const } : a)) }));
    expect(document.querySelector('[data-part="command-bar"]')).toBeNull();
    expect(screen.queryByText("Not available yet")).toBeNull();
    cleanup();
    await view(data({ team: TEAM!.map((a) => (a.agent === "main" ? { ...a, state: "switched_off" as const } : a)) }));
    expect(document.querySelector('[data-ask="unavailable"]')).toHaveTextContent("Switched off");
  });
  it("no usage meter on Today any more (it moved to Settings, Plan and usage)", async () => {
    await view(data());
    expect(screen.queryByText(/% left/)).toBeNull();
    expect(screen.queryByRole("meter")).toBeNull();
  });
});

describe("Today: the order of the sections", () => {
  it("header, then Needs you FIRST, then the command bar, then the other cards (below it on a phone)", async () => {
    await view(data({ store: ready([{ id: "v1", starts_at: "2026-10-11T05:30:00Z", who: "Priya S.", extra: 2, topic: "Bridal sarees", status: "confirmed", here: false }]), digest: Promise.resolve(READY) }));
    const order = ["h1", "#needs-you", '[data-part="command-bar"]', '[data-part="visits"]', '[data-part="done"]', '[data-part="team"]'].map((sel) => document.querySelector(sel));
    expect(order.every(Boolean)).toBe(true);
    order.slice(1).forEach((el, i) => expect(order[i]!.compareDocumentPosition(el!) & Node.DOCUMENT_POSITION_FOLLOWING, `${i}`).toBeTruthy());
  });
  it("the other cards are store visits, then done while you slept, then your team", async () => {
    await view(data({ store: ready([{ id: "v1", starts_at: "2026-10-11T05:30:00Z", who: "Priya S.", extra: 0, topic: null, status: "confirmed", here: false }]) }));
    expect([...document.querySelectorAll('[data-screen="today"] section[data-part]:not([data-part="command-bar"])')].map((s) => s.getAttribute("data-part"))).toEqual(["visits", "done", "team"]);
  });
  it("has no spacer for a bottom bar any more: there is none", async () => {
    const { container } = await view(data());
    expect(container.querySelector('[data-screen="today"] > div[aria-hidden="true"]')).toBeNull();
  });
});

describe("Today: the order of the page (owner review, 1 Nov)", () => {
  it("greeting, the slim example line, Needs you, the assistant row, the four cards, then Finish setting up", async () => {
    await view(data({ needs: [call()], cards: { waiting: 1, money_held_paise: 0, orders_open: 0 }, store: ready([]) }), {
      exampleLine: <p data-test="example">example line</p>,
      intro: <p data-test="setup">setup card</p>,
    });
    const at = (sel: string) => document.querySelector(sel) as Element;
    const sels = ["h1", '[data-test="example"]', "#needs-you", '[data-part="command-bar"]', '[data-part="visits"]', '[data-part="done"], [aria-labelledby="done-heading"]', '[data-part="team"]', '[data-test="setup"]'];
    const order = sels.map(at);
    expect(order.map((e, i) => (e ? "" : sels[i]))).toEqual(sels.map(() => ""));
    for (let i = 1; i < order.length; i++) expect(order[i - 1].compareDocumentPosition(order[i]) & Node.DOCUMENT_POSITION_FOLLOWING, `${i}`).toBeTruthy();
  });
});

describe("Today: the side sections", () => {
  it("'Coming today' is not drawn when it was not asked, nor when it could not be read (Today never says 'Not available yet')", async () => {
    await view(data({ store: null }));
    expect(document.querySelector('[data-part="visits"]')).toBeNull();
    cleanup();
    await view(data({ store: { state: "error" } }));
    expect(document.querySelector('[data-part="visits"]')).toBeNull();
  });
  it("'Coming today' is the title, ONE line (how many and the next one, in time order) and ONE link: the calendar", async () => {
    await view(
      data({ store: ready([
        { id: "b", starts_at: "2026-10-11T10:00:00Z", who: "Mahesh, Hindupur", extra: 0, topic: "Shop restock, about 40 pieces", status: "reminder_sent", here: false },
        { id: "a", starts_at: "2026-10-11T05:30:00Z", who: "Priya S.", extra: 2, topic: "Bridal sarees", status: "confirmed", here: false },
        { id: "c", starts_at: "2026-10-11T04:30:00Z", who: "Anita R.", extra: 0, topic: null, status: "requested", here: false },
      ]) }),
    );
    const s = screen.getByRole("heading", { name: "Coming today" }).closest("section")!;
    expect(s.querySelector('[data-line="visits"]')).toHaveTextContent("3 visits · 10 am Anita R.");
    expect(within(s).getAllByRole("link")).toHaveLength(1);
    expect(within(s).getByRole("link", { name: "Open the visit calendar" })).toHaveAttribute("href", "/app/tenants/T/visits");
  });
  it("names who comes with the next visitor", async () => {
    await view(data({ store: ready([{ id: "a", starts_at: "2026-10-11T05:30:00Z", who: "Priya S.", extra: 2, topic: null, status: "confirmed", here: false }]) }));
    expect(document.querySelector('[data-line="visits"]')).toHaveTextContent("1 visit · 11 am Priya S. + 2");
  });
  it("with no visits it says so and offers the booking (the one link)", async () => {
    await view(data({ store: ready([]) }));
    const s = document.querySelector('[data-part="visits"]') as HTMLElement;
    expect(within(s).getByText("No visits booked for today.")).toBeInTheDocument();
    expect(within(s).getAllByRole("link")).toHaveLength(1);
    expect(within(s).getByRole("link", { name: "Book a visit" })).toHaveAttribute("href", "/app/tenants/T/visits#book");
  });
  it("a Viewer with no visits is offered the calendar, not the booking", async () => {
    await view(data({ store: ready([]) }), { role: "viewer" });
    const s = document.querySelector('[data-part="visits"]') as HTMLElement;
    expect(within(s).getByRole("link", { name: "Open the visit calendar" })).toBeInTheDocument();
    expect(within(s).queryByRole("link", { name: "Book a visit" })).toBeNull();
  });
  it("'Done while you slept' is ONE line of the outbox log's short sentences, with plurals, and a link only when there is an outbox page", async () => {
    const lines: Digest = { state: "ready", sent: 8, held: 0, lines: [{ kind: "reply_to_inbound", n: 6 }, { kind: "info", n: 1 }, { kind: "visit", n: 2 }, { kind: "quiet", n: 1, time: "9 am" }] };
    await view(data({ digest: Promise.resolve(lines) }));
    const s = screen.getByRole("heading", { name: "Done while you slept" }).closest("section")!;
    expect(s.querySelector('[data-line="done"]')).toHaveTextContent("Replied to 6 customers on WhatsApp · Sent our details to 1 customer · Sent visit messages to 2 customers · Held 1 message until 9 am (quiet hours)");
    expect(within(s).queryByRole("link")).toBeNull();
    cleanup();
    await view(data({ digest: Promise.resolve(lines) }), { outboxHref: "/app/tenants/T/outbox" });
    expect(screen.getByRole("link", { name: "See everything in the outbox" })).toHaveAttribute("href", "/app/tenants/T/outbox");
  });
  it("'Done while you slept' has a loading state and an empty state, and is not drawn when the log cannot be read or for someone who may not read it", async () => {
    await view(data({ digest: new Promise<Digest>(() => {}) }));
    expect(document.querySelector('[data-part="done"]')).toBeNull();
    expect(screen.getByRole("heading", { name: "Done while you slept" }).closest("section")).toHaveAttribute("aria-busy", "true");
    cleanup();
    await view(data({ digest: Promise.resolve({ state: "ready", sent: 0, held: 0, lines: [] }) }));
    expect(within(document.querySelector('[data-part="done"]') as HTMLElement).getByText("Nothing was sent in the last 24 hours.")).toBeInTheDocument();
    cleanup();
    await view(data({ digest: Promise.resolve({ state: "error" }) }));
    expect(document.querySelector('[data-part="done"]')).toBeNull();
    cleanup();
    await view(data({ digest: Promise.resolve({ state: "none" }) }));
    expect(screen.queryByRole("heading", { name: "Done while you slept" })).toBeNull();
  });
  it("'My AI team': a card per helper with where it stands and one line (those that wait for the person, then those working, first), four at most, then '+N more' and the link", async () => {
    await view(data());
    const s = screen.getByRole("heading", { name: "Office" }).closest("section")!;
    // the Lead Finder is not built yet (not_available): it is not named (owner, 4 Nov); the assistant itself is the card above
    const cards = [...s.querySelectorAll("[data-helper]")].map((c) => [c.getAttribute("data-helper"), c.getAttribute("data-status")]);
    expect(cards).toEqual([["quote_writer", "waiting"], ["followup_desk", "waiting"], ["researcher", "working"], ["order_desk", "idle"]]);
    expect(within(s.querySelector('[data-helper="quote_writer"]') as HTMLElement).getByText("Waiting for you")).toBeInTheDocument();
    expect(s.querySelector('[data-helper="quote_writer"]')).toHaveTextContent("Prepared quote 3");
    expect(within(s.querySelector('[data-helper="researcher"]') as HTMLElement).getAllByText("Working").length).toBeGreaterThan(0);
    expect(within(s).queryByText("Your assistant")).toBeNull();
    expect(within(s).getByRole("link", { name: "+1 more" })).toHaveAttribute("href", "/app/tenants/T/ai-team");
  });
  it("a Lead Desk workspace's strip is its own workers (never the shop's helpers), and it has a 'New leads' card with the newest lead and a link to the Leads", async () => {
    await view(data({ deskTeam: [
      { key: "leads", state: "idle", name: "Lead catcher", text: "Last lead: Anita R. from IndiaMART", at: "2026-10-11T04:40:00Z" },
      { key: "calls", state: "working", name: "Caller", text: "Calling Diwali leads: 12 of 40 done", at: null },
      { key: "rules", state: "off", name: "Standing rules", text: "No rule is on", at: null },
      { key: "tasks", state: "not_available", name: "Task helper", text: null, at: null },
    ] }));
    const s = screen.getByRole("heading", { name: "Office" }).closest("section")!;
    // a worker whose part cannot be read (the Task helper here) is left out: Today never says "Not available yet"
    expect([...s.querySelectorAll("[data-helper]")].map((c) => c.textContent)).toEqual(["CallerWorkingCalling Diwali leads: 12 of 40 done", "Lead catcherIdleLast lead: Anita R. from IndiaMART · 20m", "Standing rulesOffNo rule is on"]);
    expect(within(s).queryByText(/Quote Writer/)).toBeNull();
    expect(within(s).getByRole("link", { name: "Open the office" })).toHaveAttribute("href", "/app/tenants/T/ai-team");
    const n = document.querySelector('[data-part="new-leads"]') as HTMLElement;
    expect(within(n).getByRole("heading", { name: "New leads" })).toBeInTheDocument();
    expect(n).toHaveTextContent("Last lead: Anita R. from IndiaMART · 20m");
    expect(within(n).getByRole("link", { name: "Open leads" })).toHaveAttribute("href", "/app/tenants/T/lead-desk"); // there is no page at /leads
  });
  it("'Money held' is for the people who run the business, only when money is held or an order is open", async () => {
    await view(data({ cards: { waiting: 3, money_held_paise: 12000000, orders_open: 3 } }));
    const m = document.querySelector('[data-part="money"]') as HTMLElement;
    expect(within(m).getByRole("heading", { name: "Money held" })).toBeInTheDocument();
    expect(m).toHaveTextContent("₹1,20,000");
    expect(m).toHaveTextContent("3 orders open");
    expect(within(m).getByRole("link", { name: "Open orders" })).toHaveAttribute("href", "/app/tenants/T/orders");
    cleanup();
    await view(data());
    expect(document.querySelector('[data-part="money"]')).toBeNull(); // nothing held, nothing open
  });
  it("no 'New leads' card for a business type without Lead Desk", async () => {
    await view(data());
    expect(document.querySelector('[data-part="new-leads"]')).toBeNull();
  });
  it("'My AI team' is not drawn when the helpers could not be read (Today never says 'Not available yet')", async () => {
    await view(data({ team: null }));
    expect(screen.queryByRole("heading", { name: "Office" })).toBeNull();
  });
});

describe("Today: the count is the cards", () => {
  it("the badge says 3 for three cards, one of them a visit your assistant proposed (the API already counts it)", async () => {
    await view(data({ cards: { waiting: 3, money_held_paise: 0, orders_open: 0 }, needs: [outbox(), call(), proposal()] }));
    expect(document.querySelector("[data-count]")).toHaveAttribute("data-count", "3");
  });
  it("when the API counts more than it lists, the difference is said, never a card-less number hidden", async () => {
    await view(data({ cards: { waiting: 5, money_held_paise: 0, orders_open: 0 }, needs: [outbox(), call(), proposal()] }));
    expect(document.querySelector("[data-count]")).toHaveAttribute("data-count", "5");
  });
});

describe("Today: sending stopped", () => {
  it("a clear banner above Needs you when sending is stopped for the whole system", async () => {
    await view(data({ sending: { stopped: true } }));
    const banner = document.querySelector('[data-banner="sending-stopped"]') as HTMLElement;
    expect(banner).toHaveTextContent("Sending is stopped");
    expect(banner).toHaveTextContent("Nothing goes out and everything waits until our team switches sending back on.");
    expect(banner.compareDocumentPosition(document.querySelector("#needs-you") as Element) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
  it("a demo workspace says it is a demo and that nothing goes out, and never says 'operator' (fix-today-ask)", async () => {
    await view(data({ sending: { stopped: true } }), { demo: true });
    const banner = document.querySelector('[data-banner="sending-stopped"]') as HTMLElement;
    expect(banner).toHaveTextContent("Demo workspace: sending is switched off. Nothing goes out; you can still read and edit messages.");
    expect(banner.textContent ?? "").not.toMatch(/operator/i);
    cleanup();
    await view(data({ sending: { stopped: true } }));
    expect((document.querySelector('[data-banner="sending-stopped"]')!.textContent ?? "")).not.toMatch(/operator/i);
  });
  it("no banner when sending is on, or when it is not known (a Sales, a Viewer, a read that failed)", async () => {
    await view(data({ sending: { stopped: false } }));
    expect(document.querySelector('[data-banner="sending-stopped"]')).toBeNull();
    cleanup();
    await view(data({ sending: null }));
    expect(document.querySelector('[data-banner="sending-stopped"]')).toBeNull();
  });
});

describe("Today: sections that have no data are not drawn, and nothing is invented", () => {
  it("with nothing readable it still draws the header, and no part says 'Not available yet' (owner's review, 5 Nov: hide it instead)", async () => {
    await view({ ...NOTHING_TODAY }, { name: null });
    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(document.querySelector('[data-part="visits"]')).toBeNull();
    expect(document.querySelector('[data-part="done"]')).toBeNull();
    expect(screen.queryByText("Not available yet")).toBeNull();
    expect(screen.queryByText(/₹/)).toBeNull();
  });
});

describe("Today: the greeting names the member, respectfully, in their language (owner 31 Oct)", () => {
  it("English: the name alone, never sir or madam; Telugu: గారు; Hindi: जी; Kannada: ಅವರೇ; none when there is no name", async () => {
    await view(data(), { name: "Gowtham Reddy", hour: 20 });
    expect(document.querySelector<HTMLElement>("[data-part=\"greeting\"]")!).toHaveTextContent("Good evening, Gowtham Reddy");
    expect(document.querySelector<HTMLElement>("[data-part=\"greeting\"]")!.textContent).not.toMatch(/sir|madam/i);
    for (const [lang, tail] of [["te", "గారు"], ["hi", "जी"], ["kn", "ಅವರೇ"]] as const) {
      cleanup();
      await view(data(), { name: "Gowtham", hour: 20, lang });
      expect(document.querySelector<HTMLElement>("[data-part=\"greeting\"]")!.textContent).toBe(`${appT(lang)("today.greeting.evening")}, Gowtham ${tail}`);
    }
    cleanup();
    await view(data(), { name: null, hour: 20, lang: "te" });
    expect(document.querySelector<HTMLElement>("[data-part=\"greeting\"]")!.textContent).toBe(appT("te")("today.greeting.evening"));
  });
  it("the Live now pill sits on the greeting row (the same header as the heading), not in the top bar", async () => {
    await view(data());
    const header = document.querySelector('[data-screen="today"] > header') as HTMLElement;
    expect(header.querySelector("h1")).not.toBeNull();
    expect(header.className).toContain("md:justify-between");
  });
});

describe("app v4: Today's hero (job-app-v4.md part 2)", () => {
  const WORDS = { label: "Your assistant at work", coming: "Coming in", done: "Done today", talk: "Talk to your assistant", emptyIn: "No leads yet.", connect: "Add a connector" };
  it("shows only real rows: the newest leads with their source, the counts that could be read, the sentence; the orb opens the conversation", async () => {
    const { TodayHero } = await import("./hero/TodayHero");
    render(
      <TodayHero
        incoming={[{ id: "l1", name: "Lakshmi Silks", source: "IndiaMART", href: "/app/tenants/t/leads/l1" }]}
        results={[{ key: "quotes", text: "1,204 quotes waiting for your OK", href: "/app/tenants/t/quotes" }]}
        sentence="I called back 14 enquiries today. 2 things need your OK."
        words={WORDS}
        talkHref="/app/tenants/t/talk"
        connectHref={null}
      />,
    );
    const hero = screen.getByRole("region", { name: "Your assistant at work" });
    expect(within(hero).getAllByText("Lakshmi Silks").length).toBeGreaterThan(0);
    expect(within(hero).getAllByText("IndiaMART").length).toBeGreaterThan(0);
    expect(within(hero).getAllByText("1,204 quotes waiting for your OK").length).toBeGreaterThan(0);
    expect(within(hero).getAllByText("I called back 14 enquiries today. 2 things need your OK.").length).toBeGreaterThan(0);
    for (const a of within(hero).getAllByRole("link", { name: "Talk to your assistant" })) expect(a.getAttribute("href")).toBe("/app/tenants/t/talk");
    expect(hero.querySelector('[data-hero-in="none"]')).toBeNull();
  });
  it("no leads: one row that says so, with one action for the people who may connect a source (and none for the others)", async () => {
    const { TodayHero } = await import("./hero/TodayHero");
    render(<TodayHero incoming={[]} results={[]} sentence="" words={WORDS} talkHref="/x" connectHref="/app/tenants/t/lead-sources" />);
    expect(screen.getAllByText("No leads yet.").length).toBeGreaterThan(0);
    for (const a of screen.getAllByRole("link", { name: "Add a connector" })) expect(a.getAttribute("href")).toBe("/app/tenants/t/lead-sources");
    cleanup();
    render(<TodayHero incoming={[]} results={[]} sentence="" words={WORDS} talkHref="/x" connectHref={null} />);
    expect(screen.queryByRole("link", { name: "Add a connector" })).toBeNull();
  });
});

describe("app v4: the greeting is small, on the slim line with the date (owner, 6 Nov 2026)", () => {
  it("draws \"Good morning, Asha · <the day>\" on one line above the hero, with the page's H1 still the menu's word; without the hero, Today is as it was", async () => {
    await view({ ...NOTHING_TODAY, needs: [] }, { hero: <section aria-label="hero">hero</section> });
    const line = document.querySelector('[data-part="v4-heading"]') as HTMLElement;
    expect(line).not.toBeNull();
    expect(within(line).getByText("Good morning, Asha")).toBeInTheDocument();
    expect(within(line).getByRole("heading", { level: 1 })).toHaveTextContent("Today");
    expect(line.textContent).toContain(dayLine(NOW, "en"));
    // the hero comes after the slim line, and there is no big greeting
    expect(line.compareDocumentPosition(screen.getByRole("region", { name: "hero" })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(document.querySelectorAll('[data-part="greeting"]')).toHaveLength(1);
    cleanup();
    await view({ ...NOTHING_TODAY, needs: [] });
    expect(document.querySelector('[data-part="v4-heading"]')).toBeNull();
  });
});

describe("Today v5, quiet Today (TODAY_V5)", () => {
  const OUTCOMES = <section data-part="outcomes-stub">After the calls</section>;

  it("off: the totals and the team strip are drawn as they always were, no folded line", async () => {
    await view(data(), { outcomes: OUTCOMES });
    expect(document.querySelector('[data-part="v5-more"]')).toBeNull();
    expect(document.querySelector('[data-part="outcomes-stub"]')).not.toBeNull();
    expect(document.querySelector('[data-part="team"]')).not.toBeNull();
  });

  it("on: Needs you, the cards and the assistant stay in view; the team strip and the totals are inside ONE closed line, 'More on Today'", async () => {
    await view(data(), { v5: true, outcomes: OUTCOMES });
    const more = document.querySelector('[data-part="v5-more"]') as HTMLDetailsElement;
    expect(more).not.toBeNull();
    expect(more.open).toBe(false);
    expect(within(more).getByText("More on Today")).toBeInTheDocument();
    expect(more.querySelector('[data-part="outcomes-stub"]')).not.toBeNull();
    expect(more.querySelector('[data-part="team"]')).not.toBeNull();
    expect(document.querySelector("#needs-you")).not.toBeNull();
    expect(document.querySelector('[data-part="command-bar"]')).not.toBeNull();
    expect(document.querySelector('[data-part="team"]')?.closest("details")).toBe(more);
  });

  it("on, with nothing to fold (no team, no totals): no empty line", async () => {
    await view(data({ team: null, deskTeam: null }), { v5: true });
    expect(document.querySelector('[data-part="v5-more"]')).toBeNull();
  });
});
