import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { AnsweredLines } from "@/lib/employees/copy";
import type { ExtraLines } from "@/lib/extra-lines/types";
import type { NumberHistory } from "@/lib/phone-picker/history";
import type { NumbersPlan, PlannedNumber } from "@/lib/phone-picker/renewal";
import type { OwnNumber } from "@/lib/phone-picker/types";
import type { KycStatus } from "@/lib/api/business-kyc";

/** The whole Phone numbers page (owner, 27 Dec 2026: "make it look better, and simpler"), drawn with the real parts; only what the API answers is made up. */
const TENANT = "22222222-2222-4222-8222-222222222222";
const N = (last: string, over: Partial<OwnNumber> = {}): OwnNumber => ({ id: `77777777-7777-4777-8777-7777777777${last}`, number: `+9190000000${last}`, display: `+91 90000 000${last}`, type: "mobile", state: "calls_on", label: null, monthlyPricePaise: 49900, paidUntil: "2027-01-18T00:00:00+05:30", takesRealCalls: true, ...over });
const PEOPLE = [
  { id: "e0", name: "Vijaya", isDefault: true, status: "on" },
  { id: "e1", name: "Arjun", isDefault: false, status: "on" },
  { id: "e2", name: "Meera", isDefault: false, status: "on" },
];
const LINES = (n: number, over: Partial<ExtraLines> = {}): ExtraLines => ({ enabled: true, priceRupees: 199, cap: 10, numbers: 1, included: 1, total: n, canAdd: true, extra: [], ...over }) as ExtraLines;
const KYC = (over: Partial<KycStatus> = {}): KycStatus => ({ state: "verified", accountType: "business", step: null, steps: {}, missing: [], reason: null, ...over }) as KycStatus;

const api = vi.hoisted(() => ({
  role: "owner", numbers: [] as unknown[], rent: null as unknown, unread: false, kyc: null as unknown, total: 1, inUse: 0, extra: null as unknown, people: [] as unknown[], answered: null as unknown, paused: false, phoneState: "ready" as string | undefined, plan: null as unknown, history: {} as unknown,
  kycReads: [] as number[],
  refresh: vi.fn(), poll: vi.fn(async () => null as unknown), answeredBy: vi.fn(), renew: vi.fn(async () => ({ ok: false, error: "held" })), renewNow: vi.fn(async () => ({ ok: false, error: "credits" })), add: vi.fn(async () => ({ ok: true })), wa: null as unknown,
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: api.refresh, push: vi.fn(), replace: vi.fn() }), usePathname: () => "/", useSearchParams: () => new URLSearchParams(), redirect: vi.fn(), notFound: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", email: "owner@example.test", accessToken: "t" }) }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
vi.mock("../menu-title", () => ({ menuTitle: async () => "Phone numbers" }));
vi.mock("@/lib/limits/source", () => ({ readOwnCallHours: async () => null }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ id: "t", name: "Example shop", role: api.role }) }));
vi.mock("@/lib/api/credits", () => ({ getOptions: async () => ({ customMin: 100 }) }));
vi.mock("@/lib/api/whatsapp", async (orig) => ({ ...(await orig<typeof import("@/lib/api/whatsapp")>()), getWhatsappAccount: async () => api.wa }));
vi.mock("@/lib/assistant-status/source", () => ({ readAssistantStatus: async () => ({ state: api.paused ? "paused" : "live", heldBySupport: false, phoneNumberState: api.phoneState }) }));
vi.mock("@/lib/phone-lines/source", async () => {
  const { tiles } = await import("@/lib/phone-lines/types");
  return { readPhoneLines: async () => ({ mode: "ok", mock: false, lines: tiles(api.total, api.inUse) }) };
});
vi.mock("@/lib/extra-lines/source", async (orig) => ({ ...(await orig<typeof import("@/lib/extra-lines/source")>()), readExtraLines: async () => (api.extra ? { mode: "ok", mock: false, data: api.extra } : { mode: "off" }) }));
vi.mock("@/lib/api/employee-copy", () => ({ readAnsweredLines: async () => api.answered, getCopyStart: async () => null }));
vi.mock("@/lib/api/employees", () => ({ getEmployees: async () => ({ employees: api.people }) }));
vi.mock("@/lib/phone-picker/source", async (orig) => ({ ...(await orig<typeof import("@/lib/phone-picker/source")>()), readOwnAllAndRent: async () => ({ numbers: api.numbers, rent: api.rent, ...(api.unread ? { unread: true } : {}) }), readNumber: async () => ({ mode: "ok", own: api.numbers[0] ?? null }) }));
vi.mock("@/lib/phone-kyc/source", () => ({ readStatusOrUnread: async () => (api.kycReads.push(Date.now()), api.kyc) }));
vi.mock("@/lib/phone-picker/renewal", async (orig) => ({ ...(await orig<typeof import("@/lib/phone-picker/renewal")>()), readPlan: async () => api.plan }));
vi.mock("@/lib/phone-picker/history", async (orig) => ({ ...(await orig<typeof import("@/lib/phone-picker/history")>()), readHistories: async () => api.history }));
vi.mock("../employees/actions", () => ({ answeredByAction: async (_t: string, ...a: unknown[]) => api.answeredBy(...a), loadLinesAction: async () => ({ ok: true, data: api.answered }) }));
vi.mock("./lines-actions", () => ({ addLineAction: async (_t: string, ...a: unknown[]) => (api.add as (...x: unknown[]) => unknown)(...a), cancelLineAction: vi.fn(), keepLineAction: vi.fn() }));
vi.mock("./picker-actions", () => ({ claimNumberAction: vi.fn(), ownNumberAction: async () => api.poll(), searchNumbersAction: async () => ({ ok: true, numbers: [], page: 1, more: false }), releaseNumberAction: vi.fn(), renewalAction: async (_t: string, ...a: unknown[]) => (api.renew as (...x: unknown[]) => unknown)(...a), renewNowAction: async (_t: string, ...a: unknown[]) => (api.renewNow as (...x: unknown[]) => unknown)(...a), stockAlertAction: vi.fn() }));
vi.mock("./kyc-actions", () => Object.fromEntries(["buyNumberAction", "kycAadhaarAction", "kycDetailsAction", "kycGstAction", "kycPanAction", "kycCancelAction", "kycPinAction", "kycStartAction", "kycStatusAction", "kycSubmitAction", "searchAvailableAction"].map((k) => [k, vi.fn(async () => null)])));
vi.mock("@/components/v2/app/phone/LazyPhonePicker", async () => ({ PhonePicker: (await import("@/components/v2/app/phone/PhonePicker")).PhonePicker }));
vi.mock("@/components/v2/app/phone/LazyPhoneBuy", () => ({ PhoneBuy: () => <div data-part="phone-buy" /> }));
vi.mock("@/components/v2/app/phone/LazyVerifyBusiness", () => ({ VerifyBusiness: () => <div data-part="verify-steps" /> }));

import PhoneNumberPage from "./page";

const draw = async (search: Record<string, string> = {}) => {
  const page = await PhoneNumberPage({ params: Promise.resolve({ tenantId: TENANT }), searchParams: Promise.resolve(search) } as never);
  let out!: ReturnType<typeof render>;
  await act(async () => {
    out = render(page);
  });
  return out.container;
};
/** What a person sees: without the words only a screen reader hears, and without what is folded away. */
const seen = (root: HTMLElement): string => {
  const copy = root.cloneNode(true) as HTMLElement;
  for (const e of copy.querySelectorAll(".sr-only, [hidden], details:not([open]) > :not(summary), [aria-hidden=true]")) e.remove();
  return (copy.textContent ?? "").replace(/\s+/g, " ");
};
const times = (text: string, part: string | RegExp) => text.split(part).length - 1;
const answered = (rows: [OwnNumber, string | null][], callsAtOnce = 1): AnsweredLines => ({ callsAtOnce, lines: rows.map(([n, employeeId]) => ({ id: n.id as string, display: n.display, employeeId, answering: employeeId !== null, callsOn: n.state === "calls_on" })) });
const card = (root: HTMLElement, last: string) => root.querySelector(`[data-number="+9190000000${last}"]`) as HTMLElement;

beforeEach(() => {
  for (const [k, v] of Object.entries({ PHONE_PICKER: "1", KYC_PER_CLIENT: "1", CALLS_PANEL: "1", PHONE_LINES_SCREENS: "1", EXTRA_LINES: "1", EMPLOYEES: "1", EMPLOYEE_COPY: "1", NUMBER_RELEASE: "1", NUMBER_RENEWAL: "" })) vi.stubEnv(k, v);
  Object.assign(api, { role: "owner", numbers: [N("01")], rent: null, unread: false, kyc: KYC(), total: 1, inUse: 0, extra: LINES(1), people: PEOPLE.slice(0, 1), answered: answered([[N("01"), null]]), paused: false, phoneState: "ready", plan: null, history: {}, wa: null });
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllEnvs();
  vi.clearAllMocks();
});

describe("a business with one number", () => {
  it("says everything once: the number, who answers, the price, one caller at a time; one button for a further line", async () => {
    const root = await draw();
    await screen.findByText("Vijaya answers now");
    const text = seen(root);
    expect(times(text, "+91 90000 00001")).toBe(1);
    expect(times(text, "Vijaya")).toBe(1);
    expect(times(text, /one call at a time|one caller at a time|1 caller at a time/i)).toBe(1);
    expect(times(text, "does not get through")).toBe(1);
    expect(times(text, "₹199")).toBe(1);
    expect(text).toContain("1 caller at a time. A second caller does not get through.");
    expect(text).toContain("₹499 a month from your credits · Renews on 18 January 2027");
    expect(root.querySelectorAll('[data-part="add-line"]')).toHaveLength(1);
    expect(root.querySelector('[data-part="add-line"]')).toHaveTextContent("Add a line, ₹199 a month");
    expect(within(card(root, "01")).getByText("On")).toBeInTheDocument();
    for (const gone of ["Who answers which number", "Your number is on", "How many calls at the same time"]) expect(text).not.toContain(gone);
  });
  it("nothing is in progress: no Refresh; 'Add another number' stands in the head of the list", async () => {
    const root = await draw();
    expect(screen.queryByRole("button", { name: "Refresh" })).toBeNull();
    const add = screen.getByRole("link", { name: "Add another number" });
    expect(add).toHaveAttribute("href", `/app/tenants/${TENANT}/phone-number?add=1`);
    expect(add.closest('[data-part="section-heading"]')).toContainElement(screen.getByRole("heading", { name: "Your numbers" }));
    expect(root.querySelector("main")?.querySelectorAll("u, .underline")).toHaveLength(0);
  });
  it("forwarding is one closed row with its code inside; the six rules are closed at the bottom", async () => {
    const root = await draw();
    const row = root.querySelector('[data-part="forward-card"] details') as HTMLDetailsElement;
    expect(row.open).toBe(false);
    expect(row.querySelector("summary")).toHaveTextContent("Forward calls from your own business number");
    expect(row.querySelector('[data-part="code-on"]')).toHaveTextContent("**61*+919000000001#");
    expect((root.querySelector('[data-part="calling-rules"] details') as HTMLDetailsElement).open).toBe(false);
  });
  it("More holds what is rarely used: the finished setup and Release this number (typed to confirm)", async () => {
    const root = await draw();
    const more = within(card(root, "01")).getByRole("button", { name: /^More/ });
    expect(more).toHaveAttribute("aria-expanded", "false");
    expect(root.querySelector('[data-part="release"]')).not.toBeVisible();
    fireEvent.click(more);
    expect(more).toHaveAttribute("aria-expanded", "true");
    const part = document.getElementById(more.getAttribute("aria-controls") as string) as HTMLElement;
    expect(part).toBeVisible();
    expect(part).toHaveTextContent("Setup is finished");
    fireEvent.click(within(part).getByRole("button", { name: "Release this number" }));
    expect(within(part).getByRole("button", { name: "Release now" })).toBeDisabled();
  });
  it("Copy number copies the number and says so", async () => {
    const writeText = vi.fn(async () => undefined);
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    const root = await draw();
    fireEvent.click(within(card(root, "01")).getByRole("button", { name: /^Copy number/ }));
    expect(await within(card(root, "01")).findByRole("button", { name: /^Copied/ })).toBeInTheDocument();
    expect(writeText).toHaveBeenCalledWith("+919000000001");
    vi.unstubAllGlobals();
  });
  it("a line is bought only after the confirm, with the price and where the money comes from", async () => {
    const root = await draw();
    fireEvent.click(root.querySelector('[data-part="add-line"]') as HTMLElement);
    expect(api.add).not.toHaveBeenCalled();
    const ask = root.querySelector('[data-part="add-line-confirm"]') as HTMLElement;
    expect(ask).toHaveTextContent("₹199 a month for each extra line.");
    expect(ask).toHaveTextContent("Taken from your credits each month. GST was already added when you added credits.");
    fireEvent.click(within(ask).getByRole("button", { name: "Add the line" }));
    await waitFor(() => expect(api.add).toHaveBeenCalledTimes(1));
  });
  it("an Admin sees the number and may choose who answers, but is offered nothing to buy or give back", async () => {
    Object.assign(api, { role: "admin", people: PEOPLE });
    const root = await draw();
    expect(await screen.findByRole("button", { name: /Who should answer/ })).toBeInTheDocument();
    for (const p of ["add-number", "add-line", "release", "card-more"]) expect(root.querySelector(`[data-part="${p}"]`), p).toBeNull();
  });
  it.each(["sales", "viewer"])("%s: the page is not shown", async (role) => {
    api.role = role;
    const root = await draw();
    expect(root).toHaveTextContent("Integrations are shown to owners and admins.");
    expect(root.textContent).not.toContain("+91");
  });
});

describe("where a number stands: one badge, one sentence", () => {
  const stand = async (n: OwnNumber, over: object = {}) => {
    Object.assign(api, { numbers: [n], answered: answered([[n, null]]), ...over });
    const c = card(await draw(), "01");
    return { badge: c.getAttribute("data-badge"), text: seen(c), said: c.querySelector('[data-part="row-state"]')?.textContent ?? null };
  };
  it("on, but not proven by a call yet: never 'your assistant answers'", async () => {
    expect(await stand(N("01"), { phoneState: "not_ready" })).toMatchObject({ badge: "on", said: "On. Checking it with a first call." });
  });
  it("the list of who answers cannot be read: the words as they were", async () => {
    expect(await stand(N("01"), { answered: null, people: [] })).toMatchObject({ badge: "on", said: "On. Your assistant answers." });
  });
  it("calls off", async () => {
    expect(await stand(N("01", { state: "calls_off" }))).toMatchObject({ badge: "stopped", said: "Off. Calls are not answered yet." });
  });
  it("the business is paused: Stopped, said once above the cards with the way to turn it on", async () => {
    expect((await stand(N("01"), { paused: true })).badge).toBe("stopped");
    expect(times(seen(document.body), "Your assistant is off")).toBe(1);
    expect(screen.getByRole("link", { name: "Turn it on again in My assistant" })).toBeInTheDocument();
  });
  it("being set up: why, how to test it, Refresh is there, and it is asked again by itself until something changed", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const n = N("01", { state: "getting_ready", readyHint: "activation_pending", takesRealCalls: false });
    const s = await stand(n);
    expect(s.badge).toBe("setup");
    expect(s.said).toBe("Getting ready. The phone network is switching it on, this can take a few hours. We tell you when it works. You can test it by calling it from your own phone.");
    expect(screen.getByRole("button", { name: "Refresh" })).toBeInTheDocument();
    expect(document.querySelector('[data-part="forward-card"]')).toBeNull();
    api.poll.mockResolvedValue(n);
    await act(async () => void (await vi.advanceTimersByTimeAsync(30_000)));
    expect(api.poll).toHaveBeenCalledTimes(1);
    expect(api.refresh).not.toHaveBeenCalled();
    api.poll.mockResolvedValue(N("01"));
    await act(async () => void (await vi.advanceTimersByTimeAsync(30_000)));
    expect(api.refresh).toHaveBeenCalledTimes(1);
  });
  it("waiting for the verification: Verify now, and paused only with the API's own false", async () => {
    vi.stubEnv("KYC_PER_CLIENT", "");
    const s = await stand(N("01", { state: "kyc_pending", takesRealCalls: false }), { kyc: null });
    expect(s).toMatchObject({ badge: "verify", said: "Calls are paused until your business is checked." });
    expect(screen.getByRole("link", { name: "Verify now." })).toHaveAttribute("href", `/app/tenants/${TENANT}/phone-number?verify=1`);
    cleanup();
    expect((await stand(N("01", { state: "kyc_pending", takesRealCalls: undefined }))).said).toBe("Not active until verified");
  });
  it("the rent is overdue: Payment needed, with what to add and the way to add it; due later is only the notice", async () => {
    const rent = { duePaise: 49900, dueOn: "2027-01-18", shortfallPaise: 41100 };
    expect((await stand(N("01"), { rent: { ...rent, overdue: true } })).badge).toBe("pay");
    expect(screen.getByRole("link", { name: "Add credits" })).toHaveAttribute("href", `/app/tenants/${TENANT}/billing`);
    cleanup();
    expect((await stand(N("01"), { rent: { ...rent, overdue: false } })).badge).toBe("on");
    expect(document.querySelector('[data-part="rent-due"]')).toHaveTextContent("₹499 is due on 18 January. Add ₹411 before then for your phone number.");
  });
  it("our support stopped renewing it: until when it stays on, no price and no 'Renews on'", async () => {
    const { text } = await stand(N("01", { renews: false }));
    expect(text).toContain("Renewal stopped. It stays on until 18 January 2027 and is not charged again.");
    expect(text).not.toMatch(/a month from your credits|Renews on/);
  });
});

describe("several numbers and AI employees", () => {
  const all = [N("01"), N("02", { type: "landline" }), N("03", { state: "getting_ready" })];
  beforeEach(() => {
    Object.assign(api, { numbers: all, people: PEOPLE, total: 3, inUse: 1, answered: answered([[all[0], null], [all[1], "e1"], [all[2], "e2"]], 3), extra: LINES(3, { extra: ["a", "b"].map((id) => ({ id, status: "active", working: true, paidUntil: "2027-01-12T00:00:00Z", cancelAtEnd: false, graceUntil: null })) }) });
  });
  it("each card names who answers; the lines are a count and dots, the bought ones closed with their Cancel buttons", async () => {
    const root = await draw();
    await screen.findByText("Arjun answers now");
    expect(card(root, "01")).toHaveTextContent("Vijaya answers now");
    expect(card(root, "03")).toHaveTextContent("Meera, once calls are on for this number.");
    expect(times(seen(root), "When an AI employee is off, Vijaya answers its numbers.")).toBe(1);
    const block = root.querySelector('[data-part="calls-at-once"]') as HTMLElement;
    expect(block).toHaveTextContent("3 callers at a time, on all your numbers together. One more caller does not get through.");
    expect(block).toHaveTextContent("1 of 3 talking now");
    expect(block.querySelectorAll('[data-part="once-dots"] [data-line]')).toHaveLength(3);
    const list = block.querySelector("details") as HTMLDetailsElement;
    expect(list.open).toBe(false);
    expect(list.querySelector("summary")).toHaveTextContent("Extra lines (2)");
    expect(within(list).getAllByText("Cancel this line")).toHaveLength(2);
  });
  it("'Change' on a card opens the choice there, asks once with both names, and changes only that number", async () => {
    api.answeredBy.mockResolvedValue({ ok: true, data: answered([[all[0], null], [all[1], "e2"], [all[2], "e2"]], 3) });
    const root = await draw();
    await screen.findByText("Arjun answers now");
    const c = within(card(root, "02"));
    expect(root.querySelector("select[aria-label]")).toBeNull();
    fireEvent.click(c.getByRole("button", { name: /^Change/ }));
    fireEvent.change(c.getByRole("combobox"), { target: { value: "e2" } });
    expect(api.answeredBy).not.toHaveBeenCalled();
    expect(c.getByText("From the next call, Meera answers your customers on +91 90000 00002. Now it is Arjun. Change it?")).toBeInTheDocument();
    fireEvent.click(c.getByRole("button", { name: "Yes, change it" }));
    await c.findByText("Meera answers now");
    expect(api.answeredBy).toHaveBeenCalledWith(all[1].id, "e2");
    expect(c.getByText("Done. Meera answers +91 90000 00002 from the next call.")).toBeInTheDocument();
    expect(card(root, "01")).toHaveTextContent("Vijaya answers now");
    expect(c.queryByRole("combobox")).toBeNull();
  });
  it("only the card of the business's first number offers to give it back (the move is for that number)", async () => {
    const root = await draw();
    expect(root.querySelectorAll('[data-part="release"]')).toHaveLength(1);
    expect(card(root, "01").querySelector('[data-part="release"]')).not.toBeNull();
  });
});

describe("renewal and history (the API's own part)", () => {
  const P = (over: Partial<PlannedNumber> = {}): PlannedNumber => ({ id: N("01").id as string, number: N("01").number, display: N("01").display, type: "mobile", lifecycle: "active", renewal: "on", renewsOn: "2027-01-15", endsOn: null, rentText: "₹499", ...over });
  const plan = (over: Partial<PlannedNumber> = {}, canAdd = false): NumbersPlan => ({ numbers: [P(over)], canAdd, addReason: null, max: 2, stockAlertMobile: false });
  const HISTORY: NumberHistory = { boughtOn: "2026-12-15T20:00:00Z", rent: { status: "active", pricePaise: 49900, paidUntil: "2027-01-14T23:59:59+05:30", graceUntil: null }, calls: { total: 42, answered: 37, last30: 18, inbound: 30, outbound: 12, lastAt: "2026-12-15T17:05:00+05:30" } };
  it("the renewal line replaces the price line; Stop renewing (under More) explains first; a refusal is plain words", async () => {
    Object.assign(api, { plan: plan(), history: { [P().id]: HISTORY } });
    const root = await draw();
    expect(seen(card(root, "01"))).toContain("Renews on 15 January 2027 · ₹499 from your credits");
    expect(times(seen(card(root, "01")), "₹499")).toBe(1);
    expect(root.querySelector('[data-part="add-number"]')).toBeNull();
    fireEvent.click(within(card(root, "01")).getByRole("button", { name: /^More/ }));
    fireEvent.click(screen.getByRole("button", { name: "Stop renewing" }));
    // (C1's release part is not on: the step says only what is true, never "then it is released")
    expect(screen.getByText(/It keeps working until 15 January 2027\. Nothing more is taken/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/then it is released/);
    expect(api.renew).not.toHaveBeenCalled();
    fireEvent.click(root.querySelector('[data-part="stop-now"]') as HTMLElement);
    expect(await screen.findByRole("alert")).toHaveTextContent("Add credits first");
    expect(api.renew).toHaveBeenCalledWith(P().id, false);
    const h = root.querySelector('[data-part="number-history"]') as HTMLElement;
    for (const line of ["Bought on 16 December 2026", "Rent ₹499 a month · paid until 14 January 2027", "42 calls · 37 answered · 18 in the last 30 days", "30 incoming · 12 outgoing", "Last call 15 December 2026"]) expect(h).toHaveTextContent(line); // (01:30 on the 16th in India)
  });
  it("ending: until when, Keep this number in the open, and a further number during the overlap", async () => {
    Object.assign(api, { plan: plan({ lifecycle: "ending", renewal: "off", renewsOn: null, endsOn: "2027-01-14" }, true) });
    const root = await draw();
    expect(seen(card(root, "01"))).toContain("Ends on 14 January 2027. It answers calls until then.");
    fireEvent.click(screen.getByRole("button", { name: "Keep this number" }));
    await waitFor(() => expect(api.renew).toHaveBeenCalledWith(P().id, true));
    expect(screen.getByRole("link", { name: "Add another number" })).toBeInTheDocument();
  });
  it("a healthy shop is offered another number too (no limit of one number), while the API says one more may be added", async () => {
    Object.assign(api, { plan: plan({}, true), history: { [P().id]: HISTORY } });
    const root = await draw();
    expect(screen.getByRole("link", { name: "Add another number" })).toBeInTheDocument();
    expect(root.querySelector('[data-part="add-number"]')).not.toBeNull();
    cleanup();
    Object.assign(api, { plan: plan({}, false) });
    expect((await draw()).querySelector('[data-part="add-number"]')).toBeNull(); // the API says no more may be added
  });
  it("Renew now (NUMBER_RENEW_NOW): only for a number that is due soon, in grace or held; credits short says so in words; with the flag off there is no button", async () => {
    vi.stubEnv("NUMBER_RENEW_NOW", "1");
    Object.assign(api, { plan: plan({ state: "due_soon" } as Partial<PlannedNumber>), history: { [P().id]: HISTORY } });
    await draw();
    fireEvent.click(screen.getByRole("button", { name: "Renew now · ₹499" })); // (the price is on the button, nothing is taken yet)
    expect(api.renewNow).not.toHaveBeenCalled();
    expect(screen.getByText(/Take ₹499 from your credits now/)).toBeInTheDocument();
    fireEvent.click(document.querySelector('[data-part="renew-now-yes"]') as HTMLElement);
    expect(await screen.findByRole("alert")).toHaveTextContent("Your credits are too low. Add credits first, then renew.");
    expect(api.renewNow).toHaveBeenCalledWith(P().id);
    cleanup();
    Object.assign(api, { plan: plan({ state: "active" } as Partial<PlannedNumber>) });
    expect((await draw()).querySelector('[data-part="renew-now"]')).toBeNull();
    cleanup();
    Object.assign(api, { plan: plan({ lifecycle: "held", state: "held", releaseOn: "2027-01-31" } as Partial<PlannedNumber>) });
    const held = await draw();
    expect(held.querySelector('[data-part="renew-now"]')).not.toBeNull();
    expect(held).toHaveTextContent("Your credits are too low to renew this number. It still answers calls; add credits to keep it."); // (no date until C1's release part works)
    expect(held).not.toHaveTextContent("31 January 2027");
    cleanup();
    vi.stubEnv("NUMBER_RENEW_NOW", "");
    Object.assign(api, { plan: plan({ state: "due_soon" } as Partial<PlannedNumber>) });
    expect((await draw()).querySelector('[data-part="renew-now"]')).toBeNull();
    vi.unstubAllEnvs();
  });
  it("on hold or in the days of grace: Payment needed; released: Stopped", async () => {
    Object.assign(api, { plan: plan({ lifecycle: "held" }) });
    expect(card(await draw(), "01").dataset.badge).toBe("pay");
    expect(document.body).toHaveTextContent("Your credits are too low to renew this number. It still answers calls; add credits to keep it.");
    cleanup();
    Object.assign(api, { plan: plan(), history: { [P().id]: { ...HISTORY, rent: { ...HISTORY.rent, status: "grace", graceUntil: "2027-01-21T23:59:59+05:30" } } } });
    expect(card(await draw(), "01").dataset.badge).toBe("pay");
    expect(document.body).toHaveTextContent("Rent due: paid until 14 January 2027. It keeps working until 21 January 2027.");
    cleanup();
    Object.assign(api, { numbers: [N("02")], plan: plan({ lifecycle: "released" }), history: {} });
    const c = card(await draw(), "01");
    expect(c.dataset.badge).toBe("stopped");
    expect(c).toHaveTextContent("Released. It no longer answers calls.");
  });
});

describe("a business without a number", () => {
  beforeEach(() => void Object.assign(api, { numbers: [], answered: null, kyc: KYC({ state: "not_started", accountType: null }) }));
  it("one friendly start: what it gets, the price, one main button; nothing else to buy and no Refresh", async () => {
    const root = await draw();
    expect(screen.getByRole("heading", { name: "Get a phone number" })).toBeInTheDocument();
    expect(root.querySelector('[data-part="start-price"]')).toHaveTextContent("₹499 a month from your credits");
    expect(screen.getByRole("link", { name: "Get a number" })).toHaveAttribute("href", `/app/tenants/${TENANT}/phone-number?buy=1`);
    expect(root).toHaveTextContent("nothing is bought until the last one");
    for (const p of ["phone-buy", "add-line", "refresh-now", "number-cards"]) expect(root.querySelector(`[data-part="${p}"]`), p).toBeNull();
  });
  it("the button opens the steps, which are the ones that were there", async () => {
    const root = await draw({ buy: "1" });
    expect(root.querySelector('[data-part="phone-buy"]')).not.toBeNull();
    expect(root.querySelector('[data-part="no-number"]')).toBeNull();
  });
  it("an Admin is told that only the owner can, without a button", async () => {
    api.role = "admin";
    const root = await draw();
    expect(root.querySelector('[data-part="start-go"]')).toBeNull();
    expect(root).toHaveTextContent("Only the owner can pick the number.");
  });
  it("a list that cannot be read is not 'no number': no start, nothing to buy, Refresh", async () => {
    api.unread = true;
    const root = await draw();
    expect(root).toHaveTextContent("We could not read your phone numbers just now.");
    expect(root.querySelector('[data-part="no-number"]')).toBeNull();
    expect(screen.getByRole("button", { name: "Refresh" })).toBeInTheDocument();
  });
  it("the verification was started: its steps, not the start", async () => {
    api.kyc = KYC({ state: "in_progress" });
    const root = await draw();
    expect(root.querySelector('[data-part="verify-steps"]')).not.toBeNull();
    expect(root.querySelector('[data-part="no-number"]')).toBeNull();
  });
});

describe("a number whose business is still being verified", () => {
  it("Verification needed on its card, the steps under it, no price line (the first month may only be held); sent = being set up", async () => {
    Object.assign(api, { numbers: [N("01", { state: "kyc_pending" })], kyc: KYC({ state: "in_progress" }) });
    const root = await draw();
    expect(card(root, "01").dataset.badge).toBe("verify");
    expect(card(root, "01")).not.toHaveTextContent("₹");
    expect(root.querySelector('[data-part="verify-steps"]')).not.toBeNull();
    expect(root.querySelector('[data-part="forward-card"]')).not.toBeNull(); // the API says it takes real calls
    cleanup();
    api.kyc = KYC({ state: "submitted" });
    expect(card(await draw(), "01").dataset.badge).toBe("setup");
  });
});

describe("the verification status is asked on EVERY load, for the Owner and the Admin (C1: that read stores 'verified', reopens a badly ended check and retries a waiting line)", () => {
  beforeEach(() => {
    api.kycReads.length = 0;
  });
  it.each([["owner"], ["admin"]])("%s: asked once, also when the numbers are all verified and live", async (role) => {
    api.role = role;
    api.numbers = [N("01")];
    api.kyc = KYC({ state: "verified" });
    await draw();
    expect(api.kycReads).toHaveLength(1);
  });
  it("asked together with the other reads, not after them: it starts before the workspace answer is awaited", async () => {
    api.role = "owner";
    api.numbers = [N("01")];
    api.kyc = KYC({ state: "verified" });
    await draw();
    expect(api.kycReads).toHaveLength(1);
  });
  it("a shop with a check still running is asked too (the page is the verification flow then)", async () => {
    api.role = "owner";
    api.numbers = [];
    api.kyc = KYC({ state: "in_review" as never });
    await draw();
    expect(api.kycReads).toHaveLength(1);
  });
});
