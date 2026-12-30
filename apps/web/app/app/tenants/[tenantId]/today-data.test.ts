import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { parseCallRequestPage, parseOutboxPage } from "@/lib/api/outbox";
import { CALL_JSON, PRICE_JSON, page } from "@/lib/api/outbox-fixtures";
import { agentsStatus, todayFor } from "@/test/screens/today-fixtures";
import { parseNeedsYouItem } from "@/lib/api/today";
import { TODAY_VISITS, parseVisitFixture, slotsJson, visitJson } from "@/lib/api/visits-fixtures";

const getToday = vi.fn();
const getAgentsStatus = vi.fn();
const listOutboxApprovals = vi.fn();
const listCallRequests = vi.fn();
const listOutboxMessages = vi.fn();
const fetchQuotes = vi.fn();
vi.mock("@/lib/api/today", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/today")>()), getToday: (...a: unknown[]) => getToday(...a), getAgentsStatus: (...a: unknown[]) => getAgentsStatus(...a) }));
vi.mock("@/lib/api/outbox", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/outbox")>()),
  listOutboxApprovals: (...a: unknown[]) => listOutboxApprovals(...a),
  listCallRequests: (...a: unknown[]) => listCallRequests(...a),
  listOutboxMessages: (...a: unknown[]) => listOutboxMessages(...a),
  getOutboxSettings: (...a: unknown[]) => getOutboxSettings(...a),
}));
const getTodayVisits = vi.fn();
const getSlots = vi.fn();
const listVisits = vi.fn();
const getAiUsageWeek = vi.fn();
const getOutboxSettings = vi.fn();
vi.mock("@/lib/api/visits", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/visits")>()),
  getTodayVisits: (...a: unknown[]) => getTodayVisits(...a),
  getSlots: (...a: unknown[]) => getSlots(...a),
  listVisits: (...a: unknown[]) => listVisits(...a),
  getAiUsageWeek: (...a: unknown[]) => getAiUsageWeek(...a),
}));
vi.mock("@/lib/api/quotes", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/quotes")>()), fetchQuotes: (...a: unknown[]) => fetchQuotes(...a), fetchQuote: async () => { throw new ApiRequestError(500, "api_error", "x"); } }));

const summaryBrief = vi.fn();
vi.mock("@/lib/api/today-summary", () => ({ summaryBrief: (...a: unknown[]) => summaryBrief(...a), summaryEnquiry: async () => undefined }));
const getCallBrief = vi.fn();
vi.mock("@/lib/api/calls", () => ({ getCallBrief: (...a: unknown[]) => getCallBrief(...a) }));

const readMyProfileCached = vi.fn();
const fetchMembers = vi.fn();
const readBalance = vi.fn(async (..._a: unknown[]): Promise<unknown> => null);
vi.mock("@/lib/balance/source", () => ({ readBalance: (...a: unknown[]) => readBalance(...a) }));
vi.mock("../../me-read", () => ({ readMyProfileCached: (...a: unknown[]) => readMyProfileCached(...a) }));
vi.mock("@/lib/api/orders", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/orders")>()), fetchMembers: (...a: unknown[]) => fetchMembers(...a) }));

import { readDisplayName, readToday } from "./today-data";

const T = "22222222-2222-4222-8222-222222222222";

beforeEach(() => {
  vi.clearAllMocks();
  summaryBrief.mockResolvedValue(undefined); // (the Today summary is off or holds nothing: the call routes are asked)
  getToday.mockResolvedValue(todayFor("owner"));
  getAgentsStatus.mockResolvedValue(agentsStatus());
  listOutboxApprovals.mockResolvedValue(parseOutboxPage(page([PRICE_JSON])));
  listCallRequests.mockResolvedValue(parseCallRequestPage(page([CALL_JSON])));
  listOutboxMessages.mockResolvedValue(parseOutboxPage(page([])));
  fetchQuotes.mockResolvedValue([]);
  getTodayVisits.mockResolvedValue({ date: "2026-10-11", items: TODAY_VISITS });
  getSlots.mockResolvedValue(slotsJson("2026-10-11"));
  listVisits.mockResolvedValue({ from: "2026-10-11", to: "2026-12-11", items: [] });
  getOutboxSettings.mockResolvedValue({ platform_switch_on: true, auto_send_enabled: true, per_customer_daily_limit: 3 });
  getAiUsageWeek.mockResolvedValue({ week_percent: 12, resets_at_week: "2026-10-18T18:30:00Z" });
});

describe("readToday with `lean` (design system v6): what the page never draws is not asked for", () => {
  it("makes no read for the overnight digest, the first free time or the weekly usage, and still asks for what is drawn", async () => {
    const data = await readToday("tok", T, "owner", Date.now, { lean: true });
    expect(listOutboxMessages).not.toHaveBeenCalled();
    expect(getSlots).not.toHaveBeenCalled();
    expect(getAiUsageWeek).not.toHaveBeenCalled();
    expect(getTodayVisits).toHaveBeenCalledTimes(1); // "Your day"
    expect(getOutboxSettings).toHaveBeenCalledTimes(1); // the stopped-sending banner
    expect(data.digest).toBeNull();
    expect(data.needs?.length).toBeGreaterThan(0);
  });
  it("the older look (not lean) keeps all three", async () => {
    await readToday("tok", T, "owner");
    expect(listOutboxMessages).toHaveBeenCalled();
    expect(getSlots).toHaveBeenCalled();
    expect(getAiUsageWeek).toHaveBeenCalled();
  });
});

describe("readToday: the cards", () => {
  it("makes one card per item in the API's order, with the words of a message and the reason of a call joined by id", async () => {
    const data = await readToday("tok", T, "owner");
    expect(data.needs?.map((c) => c.type)).toEqual(["outbox", "call", "item", "item", "item"]);
    const [message, request] = data.needs!;
    expect(message).toMatchObject({ type: "outbox", id: PRICE_JSON.id, customer: "Synthetic Buyer", message: { language: "te", flags: ["money"], category: "reply_to_inbound" } });
    expect(request).toMatchObject({ type: "call", request: { reason: CALL_JSON.reason, language: CALL_JSON.language } });
    expect(data.cards.waiting).toBe(5);
  });
  it("a billing-exempt workspace (plan early_access, Release 2) gets no card asking for money; a paying one keeps it", async () => {
    const money = (kind: string) => ({ kind, id: `00000000-0000-4000-8000-00000000000${kind.length % 10}`, customer: "x", city: null, agent: "followup_desk", summary: "₹ balance is low · Top up", at: "2026-10-11T03:12:00Z", amount_paise: null, target: { type: "billing", id: "00000000-0000-4000-8000-000000000001" } });
    const base = todayFor("owner");
    const items = ["credits_low", "line_renewal", "voice_credits"].map((k) => parseNeedsYouItem(money(k)));
    getToday.mockResolvedValue({ ...base, needs_you: [...items, ...base.needs_you] });
    readBalance.mockResolvedValueOnce({ paise: 0, text: "₹0", low: false, minutesEstimate: 0, planName: null, topupAvailable: false, freeStartLeftPaise: null, exempt: true });
    const kinds = (d: Awaited<ReturnType<typeof readToday>>) => (d.needs ?? []).map((n) => ("item" in n && typeof n.item === "object" ? n.item.kind : n.type));
    expect(kinds(await readToday("tok", T, "owner"))).not.toEqual(expect.arrayContaining(["credits_low"]));
    expect(kinds(await readToday("tok", T, "owner")).filter((k) => ["credits_low", "line_renewal", "voice_credits"].includes(k))).toHaveLength(3); // the next read: not exempt (null balance)
    readBalance.mockReset().mockResolvedValue(null);
  });
  it("a card whose words are not in the queue still appears, without them", async () => {
    listOutboxApprovals.mockResolvedValue(parseOutboxPage(page([])));
    listCallRequests.mockRejectedValue(new ApiRequestError(500, "api_error", "x"));
    const data = await readToday("tok", T, "owner");
    expect(data.needs?.[0]).toMatchObject({ type: "outbox", message: null });
    expect(data.needs?.[1]).toMatchObject({ type: "call", request: null });
  });
  it("a caller who asked for a person or agreed a visit (C1 #347, #354): the call says the lead and the time; Book opens Visits on that India day and time", async () => {
    const CALL = "33333333-3333-4333-8333-333333333333";
    const LEAD = "44444444-4444-4444-8444-444444444444";
    const base = todayFor("owner").needs_you[0];
    getToday.mockResolvedValue({ ...todayFor("owner"), needs_you: [
      { ...base, kind: "person_requested", id: CALL, agent: "followup_desk", target: { type: "phone_call", id: CALL } },
      { ...base, kind: "visit_requested", id: CALL, agent: "followup_desk", target: { type: "phone_call", id: CALL } },
    ] });
    getCallBrief.mockResolvedValue({ leadId: LEAD, gist: "Wants a visit.", visitAt: "2026-11-03T04:30:00Z" });
    const [person, visit] = (await readToday("tok", T, "owner")).needs!;
    expect(getCallBrief).toHaveBeenCalledWith("tok", T, CALL);
    expect(person).toMatchObject({ type: "person", id: CALL, leadHref: `/app/tenants/${T}/leads/${LEAD}`, visitAt: null, bookHref: null });
    expect(visit).toMatchObject({ type: "person", visitAt: "2026-11-03T04:30:00Z", bookHref: `/app/tenants/${T}/visits?date=2026-11-03&time=10%3A00&lead=${LEAD}` });
    getCallBrief.mockRejectedValue(new ApiRequestError(500, "api_error", "x"));
    const [unread] = (await readToday("tok", T, "owner")).needs!;
    expect(unread).toMatchObject({ type: "person", leadHref: null, gist: null }); // the card stays, without Call back
  });
  it("Book this visit (C1, 22 Dec 2026): a brief with visit_asked gives the card its `book` (the asked visit, the name, the workspace); without it the card is as before", async () => {
    const CALL = "33333333-3333-4333-8333-333333333333";
    const base = todayFor("owner").needs_you[0];
    getToday.mockResolvedValue({ ...todayFor("owner"), needs_you: [{ ...base, kind: "visit_requested", id: CALL, agent: "followup_desk", target: { type: "phone_call", id: CALL } }] });
    const visitAsked = { at: null, dayText: "Sunday", timeText: null, bookable: true, reason: null };
    getCallBrief.mockResolvedValue({ leadId: null, gist: null, visitAt: null, visitAsked, name: "Ravi" });
    expect((await readToday("tok", T, "owner")).needs![0]).toMatchObject({ type: "person", book: { asked: visitAsked, name: "Ravi", base: `/app/tenants/${T}` } });
    getCallBrief.mockResolvedValue({ leadId: null, gist: null, visitAt: null });
    expect((await readToday("tok", T, "owner")).needs![0]).not.toHaveProperty("book");
    getCallBrief.mockResolvedValue({ leadId: null, gist: null, visitAt: null, visitAsked: null, name: null });
    expect((await readToday("tok", T, "owner")).needs![0]).not.toHaveProperty("book");
  });
  it("the caller's name is the one the call knows, and the same person's calls for the same time are one card (owner, 27 Dec 2026: five cards 'A caller')", async () => {
    const id = (n: number) => `33333333-3333-4333-8333-33333333333${n}`;
    const LEAD = "44444444-4444-4444-8444-444444444444";
    const base = todayFor("owner").needs_you[0];
    getToday.mockResolvedValue({ ...todayFor("owner"), needs_you: [1, 2, 3].map((n) => ({ ...base, customer: "A caller", kind: "visit_requested", id: id(n), agent: "followup_desk", target: { type: "phone_call", id: id(n) } })) });
    const visitAsked = { at: "2026-12-28T05:30:00Z", dayText: null, timeText: null, bookable: true, reason: null };
    getCallBrief.mockImplementation(async (_t: string, _w: string, call: string) => ({ leadId: LEAD, gist: null, visitAt: "2026-12-28T05:30:00Z", visitAsked, name: call === id(2) ? "Meena" : null }));
    const needs = (await readToday("tok", T, "owner")).needs!;
    expect(needs).toHaveLength(1);
    expect(needs[0]).toMatchObject({ id: id(1), customer: "Meena", also: [id(2), id(3)], book: { name: "Meena" } });
    getCallBrief.mockReset();
  });
  it("a to-do from a test call (C1 #1709, item 25) gives its card `test`; an unmarked item (or an older API) none", async () => {
    const CALL = "33333333-3333-4333-8333-333333333333";
    const base = todayFor("owner").needs_you[0];
    const item = { ...base, kind: "person_requested", id: CALL, agent: "followup_desk", target: { type: "phone_call", id: CALL } };
    getToday.mockResolvedValue({ ...todayFor("owner"), needs_you: [{ ...item, fromTestCall: true }, { ...item, kind: "follow_up_owed" }] });
    getCallBrief.mockResolvedValue({ leadId: null, gist: null, visitAt: null });
    const [marked, plain] = (await readToday("tok", T, "owner")).needs!;
    expect(marked).toMatchObject({ type: "person", test: true });
    expect(plain).not.toHaveProperty("test");
  });
  it("Book this visit on the summary path (C1 #1709: call_briefs carry visit_asked and name): the card gets its button exactly as from the call route, and the call is not read", async () => {
    const CALL = "33333333-3333-4333-8333-333333333333";
    const base = todayFor("owner").needs_you[0];
    getToday.mockResolvedValue({ ...todayFor("owner"), needs_you: [{ ...base, kind: "visit_requested", id: CALL, agent: "followup_desk", target: { type: "phone_call", id: CALL } }] });
    const visitAsked = { at: "2026-12-27T05:30:00Z", dayText: "Sunday", timeText: "11", bookable: true, reason: null };
    summaryBrief.mockResolvedValue({ leadId: null, gist: null, visitAt: null, visitAsked, name: "Ravi" });
    expect((await readToday("tok", T, "owner")).needs![0]).toMatchObject({ type: "person", book: { asked: visitAsked, name: "Ravi", base: `/app/tenants/${T}` } });
    expect(getCallBrief).not.toHaveBeenCalled();
    summaryBrief.mockResolvedValue({ leadId: null, gist: null, visitAt: null }); // a summary of before #1709: no button, as before
    expect((await readToday("tok", T, "owner")).needs![0]).not.toHaveProperty("book");
  });
  it("TODAY_SUMMARY_SCREENS: a brief the summary holds is used and the call is not read; one it read nothing for keeps the card without Call back; one it does not hold is asked of the call route", async () => {
    const CALL = "33333333-3333-4333-8333-333333333333";
    const CALL2 = "55555555-5555-4555-8555-555555555555";
    const LEAD = "44444444-4444-4444-8444-444444444444";
    const base = todayFor("owner").needs_you[0];
    getToday.mockResolvedValue({ ...todayFor("owner"), needs_you: [
      { ...base, kind: "person_requested", id: CALL, agent: "followup_desk", target: { type: "phone_call", id: CALL } },
      { ...base, kind: "person_requested", id: CALL2, agent: "followup_desk", target: { type: "phone_call", id: CALL2 } },
    ] });
    summaryBrief.mockImplementation(async (_t: string, id: string) => (id === CALL ? { leadId: LEAD, gist: "From the summary.", visitAt: null } : null));
    const [held, empty] = (await readToday("tok", T, "owner")).needs!;
    expect(getCallBrief).not.toHaveBeenCalled();
    expect(held).toMatchObject({ type: "person", leadHref: `/app/tenants/${T}/leads/${LEAD}`, gist: "From the summary." });
    expect(empty).toMatchObject({ type: "person", leadHref: null, gist: null });
    summaryBrief.mockResolvedValue(undefined);
    getCallBrief.mockResolvedValue({ leadId: LEAD, gist: "From the route.", visitAt: null });
    expect((await readToday("tok", T, "owner")).needs![0]).toMatchObject({ gist: "From the route." });
    expect(getCallBrief).toHaveBeenCalledTimes(2);
  });
  it("an empty customer name (a lead with no company) becomes null", async () => {
    getToday.mockResolvedValue({ ...todayFor("owner"), needs_you: [{ ...todayFor("owner").needs_you[0], customer: "" }] });
    expect((await readToday("tok", T, "owner")).needs?.[0]).toMatchObject({ customer: null });
  });
  it("Today unreadable: needs is null, the team is still read", async () => {
    getToday.mockRejectedValue(new ApiRequestError(500, "api_error", "x"));
    const data = await readToday("tok", T, "owner");
    expect(data.needs).toBeNull();
    expect(data.team).toHaveLength(7);
    expect(listOutboxApprovals).not.toHaveBeenCalled();
  });
  it("a rejected session is thrown so the page can send the person to sign in, from any of the reads", async () => {
    getToday.mockRejectedValue(new ApiAuthError("x"));
    await expect(readToday("tok", T, "owner")).rejects.toThrow(ApiAuthError);
    getToday.mockResolvedValue(todayFor("owner"));
    listOutboxApprovals.mockRejectedValue(new ApiAuthError("x"));
    await expect(readToday("tok", T, "owner")).rejects.toThrow(ApiAuthError);
  });
});

describe("readToday: the outbox log", () => {
  it("starts reading it at once as one promise that never rejects", async () => {
    listOutboxMessages.mockRejectedValue(new ApiRequestError(500, "api_error", "x"));
    const data = await readToday("tok", T, "owner");
    await expect(data.digest).resolves.toEqual({ state: "error" });
  });
  it("is not asked for a Viewer", async () => {
    getToday.mockResolvedValue(todayFor("viewer"));
    const data = await readToday("tok", T, "viewer");
    expect(data.digest).toBeNull();
    expect(listOutboxMessages).not.toHaveBeenCalled();
  });
});


const NOW = Date.parse("2026-10-11T05:00:00Z"); // 10:30 in India, Sunday 11 October
const clock = () => NOW;

describe("readToday: at the store today", () => {
  it("reads today's visits and the first free time still to come", async () => {
    getSlots.mockResolvedValue({ ...slotsJson("2026-10-11"), slots: slotsJson("2026-10-11").slots.map((s, i) => ({ ...s, free: i < 2 ? 0 : 2, past: i < 1 })) });
    const data = await readToday("tok", T, "owner", clock);
    expect(getTodayVisits).toHaveBeenCalledWith("tok", T);
    expect(getSlots).toHaveBeenCalledWith("tok", T, "2026-10-11");
    expect(data.store).toMatchObject({ state: "ready", slots: "free", nextFree: slotsJson("2026-10-11").slots[2].starts_at });
    expect(data.store && data.store.state === "ready" && data.store.visits.map((v) => [v.who, v.status, v.here])).toEqual([["Anita R.", "requested", false], ["Priya S.", "confirmed", false], ["Lakshmi Textiles", "reminder_sent", false]]);
  });
  it("a customer who has arrived is 'here'", async () => {
    getTodayVisits.mockResolvedValue({ date: "2026-10-11", items: [{ ...TODAY_VISITS[1], visit_status: "arrived" }] });
    const data = await readToday("tok", T, "owner", clock);
    expect(data.store && data.store.state === "ready" && data.store.visits[0].here).toBe(true);
  });
  it("the rest of the day: full, closed, or unknown when the slots cannot be read", async () => {
    getSlots.mockResolvedValue({ ...slotsJson("2026-10-11"), slots: slotsJson("2026-10-11").slots.map((s) => ({ ...s, free: 0 })) });
    expect((await readToday("tok", T, "owner", clock)).store).toMatchObject({ slots: "full", nextFree: null });
    getSlots.mockResolvedValue({ ...slotsJson("2026-10-11"), open: false, reason: "closed_date", slots: [] });
    expect((await readToday("tok", T, "owner", clock)).store).toMatchObject({ slots: "closed" });
    getSlots.mockRejectedValue(new ApiRequestError(500, "api_error", "x"));
    expect((await readToday("tok", T, "owner", clock)).store).toMatchObject({ state: "ready", slots: "unknown", nextFree: null });
  });
  it("visits that cannot be read are an error state, not an empty day", async () => {
    getTodayVisits.mockRejectedValue(new ApiRequestError(500, "api_error", "x"));
    expect((await readToday("tok", T, "owner", clock)).store).toEqual({ state: "error" });
  });
  it("any role is asked, a Viewer too (every member reads the visits)", async () => {
    getToday.mockResolvedValue(todayFor("viewer"));
    const data = await readToday("tok", T, "viewer", clock);
    expect(getTodayVisits).toHaveBeenCalled();
    expect(data.store).toMatchObject({ state: "ready" });
  });
  it("a rejected session is thrown", async () => {
    getTodayVisits.mockRejectedValue(new ApiAuthError("x"));
    await expect(readToday("tok", T, "owner", clock)).rejects.toThrow(ApiAuthError);
  });
});

describe("readToday: a visit your assistant proposed", () => {
  const proposal = (id: string, over: Record<string, unknown> = {}) => parseVisitFixture(visitJson({ id, source: "assistant", status: "booked", ...over }));
  it("asks for the booked visits of the next two months and makes a card of each one the assistant proposed, newest first", async () => {
    getToday.mockResolvedValue({ ...todayFor("owner"), cards: { ...todayFor("owner").cards, waiting: 7 } }); // the API's own number already counts the two proposed visits (job AY)
    listVisits.mockResolvedValue({
      from: "2026-10-11",
      to: "2026-12-11",
      items: [
        proposal("aaaaaaaa-1111-4111-8111-000000000001", { created_at: "2026-10-10T08:00:00Z" }),
        proposal("aaaaaaaa-1111-4111-8111-000000000002", { created_at: "2026-10-11T02:00:00Z", who: "Meera K.", party_size: 1, purpose: null }),
        parseVisitFixture(visitJson({ id: "aaaaaaaa-1111-4111-8111-000000000003", source: "staff", status: "booked" })),
      ],
    });
    const data = await readToday("tok", T, "owner", clock);
    expect(listVisits).toHaveBeenCalledWith("tok", T, { from: "2026-10-11", to: "2026-12-11", status: "booked" });
    const visits = data.needs!.filter((c) => c.type === "visit");
    expect(visits.map((c) => c.type === "visit" && c.visit.who)).toEqual(["Meera K.", "Priya S."]);
    expect(data.needs!.slice(-2).map((c) => c.type)).toEqual(["visit", "visit"]); // after the API's own items
    expect(visits[0]).toMatchObject({ key: "visit-aaaaaaaa-1111-4111-8111-000000000002", at: "2026-10-11T02:00:00Z", id: "aaaaaaaa-1111-4111-8111-000000000002", visit: { partySize: 1, purpose: null, startsAt: "2026-10-14T05:00:00Z" } });
    expect(data.cards.waiting).toBe(7); // the API's number, untouched
  });
  it("never adds its own count of proposed visits to the API's: 5 stays 5 even with two cards drawn (no double count)", async () => {
    listVisits.mockResolvedValue({ from: "2026-10-11", to: "2026-12-11", items: [proposal("aaaaaaaa-1111-4111-8111-000000000001"), proposal("aaaaaaaa-1111-4111-8111-000000000002")] });
    const data = await readToday("tok", T, "owner", clock);
    expect(data.needs!.filter((c) => c.type === "visit")).toHaveLength(2);
    expect(data.cards.waiting).toBe(5);
  });
  it("is not asked for a Viewer, and a failed read draws no card (it never says 'nothing' for what it could not read)", async () => {
    getToday.mockResolvedValue(todayFor("viewer"));
    await readToday("tok", T, "viewer", clock);
    expect(listVisits).not.toHaveBeenCalled();
    getToday.mockResolvedValue(todayFor("owner"));
    listVisits.mockRejectedValue(new ApiRequestError(500, "api_error", "x"));
    const data = await readToday("tok", T, "owner", clock);
    expect(data.needs!.some((c) => c.type === "visit")).toBe(false);
    expect(data.cards.waiting).toBe(5);
  });
});

describe("readToday: this week's AI figure", () => {
  it("is read for the Owner and the Admin as a percentage only", async () => {
    expect((await readToday("tok", T, "owner", clock)).week).toEqual({ percent: 12 });
    expect((await readToday("tok", T, "admin", clock)).week).toEqual({ percent: 12 });
    expect(getAiUsageWeek).toHaveBeenCalledWith("tok", T);
  });
  it("is not asked for Sales or a Viewer", async () => {
    getToday.mockResolvedValue(todayFor("sales"));
    expect((await readToday("tok", T, "sales", clock)).week).toBeNull();
    expect((await readToday("tok", T, "viewer", clock)).week).toBeNull();
    expect(getAiUsageWeek).not.toHaveBeenCalled();
  });
  it("a figure that cannot be read is 'error', never another window's number", async () => {
    getAiUsageWeek.mockRejectedValue(new ApiRequestError(500, "api_error", "x"));
    expect((await readToday("tok", T, "owner", clock)).week).toBe("error");
  });
});


describe("readToday: is sending stopped?", () => {
  it("Owner and Admin read the system switch; stopped is true when it is off", async () => {
    expect((await readToday("tok", T, "owner", clock)).sending).toEqual({ stopped: false });
    getOutboxSettings.mockResolvedValue({ platform_switch_on: false, auto_send_enabled: true, per_customer_daily_limit: 3 });
    expect((await readToday("tok", T, "admin", clock)).sending).toEqual({ stopped: true });
    expect(getOutboxSettings).toHaveBeenCalledWith("tok", T);
  });
  it("is not asked for Sales or a Viewer", async () => {
    getToday.mockResolvedValue(todayFor("sales"));
    expect((await readToday("tok", T, "sales", clock)).sending).toBeNull();
    expect((await readToday("tok", T, "viewer", clock)).sending).toBeNull();
    expect(getOutboxSettings).not.toHaveBeenCalled();
  });
  it("a read that fails draws no banner, and a rejected session is thrown", async () => {
    getOutboxSettings.mockRejectedValue(new ApiRequestError(500, "api_error", "x"));
    expect((await readToday("tok", T, "owner", clock)).sending).toBeNull();
    getOutboxSettings.mockRejectedValue(new ApiAuthError("x"));
    await expect(readToday("tok", T, "owner", clock)).rejects.toThrow(ApiAuthError);
  });
});

describe("readDisplayName: the greeting's name", () => {
  beforeEach(() => {
    readMyProfileCached.mockReset();
    fetchMembers.mockReset();
  });
  it("is the FIRST name of the one in My profile, even when the members list has none", async () => {
    readMyProfileCached.mockResolvedValue({ displayName: "  Gowtham Reddy " });
    fetchMembers.mockResolvedValue([{ user_id: "u1", display_name: null }]);
    expect(await readDisplayName("tok", T, "u1")).toBe("Gowtham");
    expect(fetchMembers).not.toHaveBeenCalled();
  });
  it("is what the person asked to be called, before their full name", async () => {
    readMyProfileCached.mockResolvedValue({ displayName: "Lakshmi Prasad", addressAs: "Lakshmi" });
    expect(await readDisplayName("tok", T, "u1")).toBe("Lakshmi");
    readMyProfileCached.mockResolvedValue({ displayName: "Lakshmi Prasad", addressAs: "" });
    expect(await readDisplayName("tok", T, "u1")).toBe("Lakshmi");
    readMyProfileCached.mockResolvedValue({ displayName: "Lakshmi Prasad", addressAs: "Lakshmi garu" });
    expect(await readDisplayName("tok", T, "u1")).toBe("Lakshmi garu"); // what they asked to be called is used as typed
  });
  it("is never the start of an e-mail address (a name the sign-up made: stranger.one, ravi_k92)", async () => {
    fetchMembers.mockResolvedValue([{ user_id: "u1", display_name: "stranger.one" }]);
    for (const made of ["stranger.one", "ravi_k92", "asha2001", "k-r.mills"]) {
      readMyProfileCached.mockResolvedValue({ displayName: made });
      expect(await readDisplayName("tok", T, "u1"), made).toBeNull();
    }
    for (const typed of ["ravi", "Ravi.K", "లక్ష్మి"]) {
      readMyProfileCached.mockResolvedValue({ displayName: typed });
      expect(await readDisplayName("tok", T, "u1"), typed).toBe(typed);
    }
    readMyProfileCached.mockResolvedValue({ displayName: "stranger.one", addressAs: "stranger.one" });
    expect(await readDisplayName("tok", T, "u1")).toBe("stranger.one"); // typed on purpose as how to be called
  });
  it("falls back to the members list when My profile has no name or cannot be read", async () => {
    fetchMembers.mockResolvedValue([{ user_id: "u1", display_name: "Asha" }]);
    readMyProfileCached.mockResolvedValue({ displayName: null });
    expect(await readDisplayName("tok", T, "u1")).toBe("Asha");
    readMyProfileCached.mockRejectedValue(new ApiRequestError(500, "api_error", "x"));
    expect(await readDisplayName("tok", T, "u1")).toBe("Asha");
  });
  it("is null when neither knows the name, and a rejected session still throws", async () => {
    readMyProfileCached.mockResolvedValue({ displayName: " " });
    fetchMembers.mockResolvedValue([]);
    expect(await readDisplayName("tok", T, "u1")).toBeNull();
    readMyProfileCached.mockRejectedValue(new ApiAuthError("x"));
    await expect(readDisplayName("tok", T, "u1")).rejects.toThrow(ApiAuthError);
  });
});
