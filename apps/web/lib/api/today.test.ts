import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiContractError } from "./client";

const apiRequest = vi.fn();
vi.mock("./client", async (importOriginal) => ({ ...(await importOriginal<typeof import("./client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { AGENT_KEYS, getAgentsStatus, getToday, parseAgentsStatus, parseNeedsYouItem, parseRecentStep, parseTarget, parseToday } from "./today";

const TENANT = "22222222-2222-4222-8222-222222222222";
const ID = "33333333-3333-4333-8333-333333333333";
const AT = "2026-10-09T09:30:00Z";

const ITEM = { kind: "quote_approval", id: ID, customer: "Harbour Retail", city: "Hyderabad", agent: "quote_writer", summary: "Quote 3 for ₹5,000.00 is ready for your approval.", at: AT, amount_paise: 500_000, target: { type: "quote", id: ID } };
const STEP = { kind: "order_step", order_ref: "Order 4", customer: "Lakshmi Silks", text: "Order cancelled", at: AT, target: { type: "order", id: ID } };
const TODAY = { cards: { waiting: 1, money_held_paise: 40_000, orders_open: 2 }, needs_you: [ITEM], recent: [STEP] };
const AGENTS = AGENT_KEYS.map((agent, i) => ({ agent, state: i < 2 ? "not_available" : "idle", job: `Job of ${agent}`, last_event: i === 4 ? { text: "Prepared quote 3", at: AT, target: { type: "quote", id: ID } } : null }));

beforeEach(() => vi.clearAllMocks());

describe("agent state: switched off is not the same as not available", () => {
  it("accepts switched_off and keeps it distinct", () => {
    const rows = AGENTS.map((a, i) => (i === 0 ? { ...a, state: "switched_off" } : a));
    const parsed = parseAgentsStatus(rows);
    expect(parsed[0].state).toBe("switched_off");
    expect(parsed[1].state).toBe("not_available");
  });
  it("reads a last event without a target as having none (the API always sends one)", () => {
    expect(parseAgentsStatus(AGENTS.map((a, i) => (i === 3 ? { ...a, last_event: { text: "x", at: AT } } : a)))[3].last_event?.target).toBeNull();
  });
  it("still refuses a state the API does not send", () => {
    expect(() => parseAgentsStatus(AGENTS.map((a, i) => (i === 0 ? { ...a, state: "sleeping" } : a)))).toThrow(ApiContractError);
  });
});

describe("Today", () => {
  it("keeps what the item's sentence was made from (`ref`), and nothing when the API sends none", () => {
    expect(parseNeedsYouItem({ ...ITEM, ref: "3" }).ref).toBe("3");
    expect("ref" in parseNeedsYouItem(ITEM)).toBe(false);
    expect("ref" in parseNeedsYouItem({ ...ITEM, ref: 5 })).toBe(false);
    expect("ref" in parseNeedsYouItem({ ...ITEM, ref: "x".repeat(301) })).toBe(false);
  });
  it("parses the contract's shape exactly", () => {
    expect(parseToday(TODAY)).toEqual({ ...TODAY, skipped: 0 });
    expect(parseToday({ cards: { waiting: 0, money_held_paise: 0, orders_open: 0 }, needs_you: [], recent: [] }).needs_you).toEqual([]);
  });
  it("accepts a missing city and no amount", () => {
    expect(parseNeedsYouItem({ ...ITEM, city: null, amount_paise: null })).toMatchObject({ city: null, amount_paise: null });
  });
  it.each([
    ["kind", "other"], ["kind", 5], ["id", "x"], ["id", 5], ["customer", ""], ["customer", 3], ["agent", "main"], ["summary", ""], ["at", "yesterday"], ["at", 5],
    ["amount_paise", -1], ["amount_paise", 1.5], ["amount_paise", "5"], ["amount_paise", undefined], ["city", 5], ["city", undefined],
  ])("an item with %s = %j is a contract error", (key, value) => {
    expect(() => parseNeedsYouItem({ ...ITEM, [key]: value })).toThrow(ApiContractError);
  });
  it("every item and step says where Open goes", () => {
    expect(parseNeedsYouItem(ITEM).target).toEqual({ type: "quote", id: ID });
    expect(parseRecentStep(STEP).target).toEqual({ type: "order", id: ID });
    for (const type of ["quote", "lead", "enquiry", "order", "outbox_message", "call_request"]) expect(parseTarget({ type, id: ID })).toEqual({ type, id: ID });
  });
  it.each([[null], [{}], [{ type: "quote" }], [{ id: ID }], [{ type: "dashboard", id: ID }], [{ type: "quote", id: "x" }], [{ type: "quote", id: 5 }], ["quote"]])(
    "a target of %j is a contract error, on an item and on a step",
    (target) => {
      expect(() => parseTarget(target)).toThrow(ApiContractError);
      expect(() => parseNeedsYouItem({ ...ITEM, target })).toThrow(ApiContractError);
      expect(() => parseRecentStep({ ...STEP, target })).toThrow(ApiContractError);
    },
  );
  it("a known kind whose target is of a TYPE this screen does not know is a generic row, never a failed Today; `calls` (calls paused by complaints) is known", () => {
    const strange = { ...ITEM, target: { type: "something_new", id: ID } };
    const today = parseToday({ ...TODAY, needs_you: [strange, ITEM] });
    expect(today.needs_you.map((i) => i.kind)).toEqual(["unknown_item", "quote_approval"]);
    const paused = { ...ITEM, kind: "outreach_paused", customer: "Calls", agent: "followup_desk", summary: "Calls are paused: 2 people asked us to stop this week.", amount_paise: null, target: { type: "calls", id: ID } };
    expect(parseNeedsYouItem(paused)).toMatchObject({ kind: "outreach_paused", target: { type: "calls", id: ID } });
    expect(parseToday({ ...TODAY, needs_you: [paused] }).needs_you[0]).toMatchObject({ kind: "outreach_paused" });
  });
  it("an item or a step with no target at all is a contract error", () => {
    const item: Record<string, unknown> = { ...ITEM };
    const step: Record<string, unknown> = { ...STEP };
    delete item.target;
    delete step.target;
    expect(() => parseNeedsYouItem(item)).toThrow(ApiContractError);
    expect(() => parseRecentStep(step)).toThrow(ApiContractError);
  });
  const OUTBOX = { ...ITEM, kind: "outbox_approval", agent: "followup_desk", city: "Demoville", amount_paise: null, summary: "A WhatsApp message to a customer is waiting for your approval.", target: { type: "outbox_message", id: ID } };
  const CALL = { ...OUTBOX, kind: "call_approval", summary: "A request to phone a customer is waiting for your approval.", target: { type: "call_request", id: ID } };
  it("reads the two kinds job AT added (a WhatsApp message and a call, each with its own kind of target)", () => {
    const today = parseToday({ ...TODAY, needs_you: [OUTBOX, CALL, ITEM] });
    expect(today.needs_you.map((i) => [i.kind, i.target.type, i.agent, i.amount_paise])).toEqual([["outbox_approval", "outbox_message", "followup_desk", null], ["call_approval", "call_request", "followup_desk", null], ["quote_approval", "quote", "quote_writer", 500_000]]);
  });
  it("reads a caller who asked for a person (C1 #347): its target is the call", () => {
    const PERSON = { ...OUTBOX, kind: "person_requested", summary: "A caller asked to talk to a person. Call them back, then mark it done.", target: { type: "phone_call", id: ID } };
    const VISIT = { ...PERSON, kind: "visit_requested", summary: "A caller wants to visit on Tue 3 Nov, 10:00. Book it in Visits, then mark it done." };
    expect(parseToday({ ...TODAY, needs_you: [PERSON, VISIT] }).needs_you.map((i) => [i.kind, i.target.type])).toEqual([["person_requested", "phone_call"], ["visit_requested", "phone_call"]]);
  });
  it("from_test_call (C1 #1709, item 25): true marks the item; false, another type or missing (an older API) leaves it unmarked", () => {
    const PERSON = { ...ITEM, kind: "person_requested", agent: "followup_desk", amount_paise: null, target: { type: "phone_call", id: ID } };
    expect(parseNeedsYouItem({ ...PERSON, from_test_call: true }).fromTestCall).toBe(true);
    for (const v of [false, "true", 1, null]) expect(parseNeedsYouItem({ ...PERSON, from_test_call: v })).not.toHaveProperty("fromTestCall");
    expect(parseNeedsYouItem(PERSON)).not.toHaveProperty("fromTestCall");
  });
  it("a message or a call about a lead with no company has no customer name: the item says so with an empty name, the other kinds still need one", () => {
    expect(parseNeedsYouItem({ ...OUTBOX, customer: null }).customer).toBe("");
    expect(parseNeedsYouItem({ ...CALL, customer: null }).customer).toBe("");
    expect(() => parseNeedsYouItem({ ...ITEM, customer: null })).toThrow(ApiContractError);
    expect(() => parseNeedsYouItem({ ...OUTBOX, customer: "" })).toThrow(ApiContractError);
  });
  it("shows an item of a kind it does not know as a generic row instead of failing, keeps the rest in order, and logs it", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const later = { kind: "something_new", id: "44444444-4444-4444-8444-444444444444", customer: "Ramesh K.", city: "Pune", agent: "order_desk", summary: "Something new happened.", at: AT, amount_paise: 5000, target: { type: "lead", id: ID } };
    const second = { ...ITEM, kind: "followup_due", agent: "followup_desk", target: { type: "lead", id: ID } };
    const today = parseToday({ ...TODAY, needs_you: [later, ITEM, second] });
    expect(today.needs_you.map((i) => i.kind)).toEqual(["unknown_item", "quote_approval", "followup_due"]);
    expect(today.needs_you[0]).toMatchObject({ customer: "Ramesh K.", city: null, amount_paise: null, target: { type: "lead", id: ID }, summary: "Something new happened." });
    expect(today.cards).toEqual(parseToday(TODAY).cards);
    expect(today.skipped).toBe(0);
    expect(warn).toHaveBeenCalledWith(expect.stringContaining('"something_new"'));
    warn.mockRestore();
  });
  it("keeps an unknown-kind item whose target it cannot read (a row with no Open), and leaves out only one with no usable id, logged and counted", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const noId = { kind: "something_new", anything: "else", at: AT };
    const noTarget = { kind: "other_new", id: "44444444-4444-4444-8444-444444444444", customer: "A", agent: "order_desk", summary: "x", at: AT, target: { type: "spaceship", id: ID } };
    const today = parseToday({ ...TODAY, needs_you: [noId, ITEM, { kind: "other_new" }, noTarget] });
    expect(today.needs_you.map((i) => i.kind)).toEqual(["quote_approval", "unknown_item"]);
    expect(today.needs_you[1]).toMatchObject({ customer: "A", noTarget: true });
    expect(today.skipped).toBe(2);
    expect(warn).toHaveBeenCalledWith(expect.stringContaining("has no usable id"));
    expect(warn).toHaveBeenCalledWith(expect.stringContaining("has no target this screen can read"));
    warn.mockRestore();
  });
  it("a nameless unknown item says nothing about a customer, and the strict parser still refuses the kind", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const item = { kind: "brand_new", id: "44444444-4444-4444-8444-444444444444", customer: null, agent: "nobody", summary: 5, at: AT, target: { type: "lead", id: ID } };
    expect(parseToday({ ...TODAY, needs_you: [item] }).needs_you[0]).toMatchObject({ kind: "unknown_item", customer: "", agent: "followup_desk", summary: "" });
    expect(() => parseNeedsYouItem(item)).toThrow(ApiContractError);
    warn.mockRestore();
  });
  it("knows a hot lead and a calling limit (Lead Desk) and shows a kind it does not know as a generic row", () => {
    const hot = { ...ITEM, kind: "hot_lead_waiting", agent: "followup_desk", customer: null, target: { type: "lead", id: ID } };
    const paused = { ...ITEM, kind: "outreach_paused", agent: "followup_desk", customer: "Diwali leads", target: { type: "outreach_batch", id: ID } };
    const topup = { ...ITEM, kind: "topup_low", agent: "followup_desk", target: { type: "billing", id: ID } };
    const today = parseToday({ ...TODAY, needs_you: [hot, paused, topup] });
    expect(today.needs_you.map((i) => [i.kind, i.customer, i.target.type])).toEqual([["hot_lead_waiting", "", "lead"], ["outreach_paused", "Diwali leads", "outreach_batch"], ["unknown_item", "Harbour Retail", "billing"]]);
    expect(today.skipped).toBe(0);
  });
  it("still fails on an item that is not an object, has no text kind, or is a known kind with a bad field", () => {
    for (const bad of ["x", 5, null, [], {}, { ...ITEM, kind: 5 }, { ...ITEM, kind: null }, { ...ITEM, id: "x" }, { ...ITEM, agent: "main" }, { ...ITEM, amount_paise: -1 }, { ...OUTBOX, target: { type: "outbox_message", id: "x" } }, { ...CALL, target: { type: "dashboard", id: ID } }]) {
      expect(() => parseToday({ ...TODAY, needs_you: [ITEM, bad] }), JSON.stringify(bad)).toThrow(ApiContractError);
    }
  });
  it("parseNeedsYouItem stays strict about the kind (the skip is Today's, not the parser's)", () => {
    expect(() => parseNeedsYouItem({ ...ITEM, kind: "something_new" })).toThrow(ApiContractError);
  });
  it.each([["kind", "x"], ["order_ref", ""], ["customer", ""], ["text", ""], ["at", "soon"]])("a recent step with %s = %j is a contract error", (key, value) => {
    expect(() => parseRecentStep({ ...STEP, [key]: value })).toThrow(ApiContractError);
  });
  it.each([
    [null], ["x"], [[]], [{}], [{ ...TODAY, cards: null }], [{ ...TODAY, needs_you: {} }], [{ ...TODAY, recent: "no" }],
    [{ ...TODAY, cards: { ...TODAY.cards, waiting: -1 } }], [{ ...TODAY, cards: { ...TODAY.cards, money_held_paise: 1.5 } }], [{ ...TODAY, cards: { ...TODAY.cards, orders_open: "2" } }],
    [{ ...TODAY, cards: { waiting: 1, money_held_paise: 0 } }], [{ ...TODAY, recent: Array(6).fill(STEP) }],
  ])("%j is a contract error", (json) => {
    expect(() => parseToday(json)).toThrow(ApiContractError);
  });
  it("reads with the person's token from the tenant's own path (encoded)", async () => {
    apiRequest.mockResolvedValue(TODAY);
    expect(await getToday("tok", TENANT)).toEqual({ ...TODAY, skipped: 0 });
    expect(apiRequest).toHaveBeenCalledWith(`/v1/tenants/${TENANT}/today`, "tok");
    await getToday("tok", "a/b?c");
    expect(apiRequest).toHaveBeenLastCalledWith("/v1/tenants/a%2Fb%3Fc/today", "tok");
  });
  it("getToday shows what it knows when the API sends a new kind of item (no error: the unknown one is a generic row, one with nothing to open is left out)", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    apiRequest.mockResolvedValue({ ...TODAY, needs_you: [{ ...ITEM, kind: "something_new" }, ITEM, { kind: "other_new" }] });
    const got = await getToday("tok", TENANT);
    expect(got.needs_you.map((i) => i.kind)).toEqual(["unknown_item", "quote_approval"]);
    expect(got.skipped).toBe(1);
    warn.mockRestore();
  });
  it("shows nothing for an answer that does not match", async () => {
    apiRequest.mockResolvedValue({ cards: "oops" });
    await expect(getToday("tok", TENANT)).rejects.toThrow(ApiContractError);
  });
});

describe("the helpers' status", () => {
  it("is always all seven, in the contract's order", () => {
    expect(parseAgentsStatus(AGENTS).map((a) => a.agent)).toEqual(["main", "lead_finder", "researcher", "requirement_analyst", "quote_writer", "followup_desk", "order_desk"]);
    expect(parseAgentsStatus(AGENTS)[4].last_event).toEqual({ text: "Prepared quote 3", at: AT, target: { type: "quote", id: ID } });
    expect(parseAgentsStatus(AGENTS.map((a, i) => (i === 4 ? { ...a, last_event: { text: "Chat", at: AT, target: null } } : a)))[4].last_event?.target).toBeNull();
  });
  it("accepts all four states, including `switched_off` (the workspace's agents switch is off)", () => {
    const states = ["idle", "working", "switched_off", "not_available"] as const;
    const rows = parseAgentsStatus(AGENTS.map((a, i) => (i < 4 ? { ...a, state: states[i] } : a)));
    expect(rows.slice(0, 4).map((r) => r.state)).toEqual([...states]);
  });
  it.each([
    ["six", AGENTS.slice(0, 6)], ["eight", [...AGENTS, AGENTS[0]]], ["a different order", [AGENTS[1], AGENTS[0], ...AGENTS.slice(2)]], ["not a list", {}],
    ["a bad state", AGENTS.map((a, i) => (i === 3 ? { ...a, state: "asleep" } : a))],
    ["an empty job", AGENTS.map((a, i) => (i === 3 ? { ...a, job: "" } : a))],
    ["a bad last_event", AGENTS.map((a, i) => (i === 3 ? { ...a, last_event: { text: "x" } } : a))],
    ["a last_event with a bad target", AGENTS.map((a, i) => (i === 3 ? { ...a, last_event: { text: "x", at: AT, target: { type: "dashboard", id: ID } } } : a))],
    ["a missing last_event", AGENTS.map((a, i) => (i === 3 ? { agent: a.agent, state: a.state, job: a.job } : a))],
  ])("%s is a contract error", (_label, json) => {
    expect(() => parseAgentsStatus(json)).toThrow(ApiContractError);
  });
  it("reads with the person's token", async () => {
    apiRequest.mockResolvedValue(AGENTS);
    expect(await getAgentsStatus("tok", TENANT)).toHaveLength(7);
    expect(apiRequest).toHaveBeenCalledWith(`/v1/tenants/${TENANT}/agents/status`, "tok");
  });
});

describe("the voice-limit item never names our supplier or our costs to a customer (owner, 13 Nov 2026)", () => {
  it("voice_credits keeps its kind but its sentence is only the balance and Top up, whatever the API wrote", async () => {
    const { parseNeedsYouItem } = await import("./today");
    const item = parseNeedsYouItem({ kind: "voice_credits", id: "11111111-aaaa-4aaa-8aaa-000000000001", customer: "Your business", city: null, agent: "order_desk", summary: "Cartesia voice used this month's credits. Overage charges apply now.", at: "2026-11-13T10:00:00Z", amount_paise: null, target: { type: "billing", id: "22222222-2222-4222-8222-222222222222" } });
    expect(item.kind).toBe("voice_credits");
    expect(item.summary).toBe("₹ balance is low · Top up");
    expect(item.summary).not.toMatch(/Cartesia|credits|overage/i);
  });
});

describe("an extra line that could not be renewed (26 Nov 2026, migration 20261231992500)", () => {
  it("is read as its own kind: 'Your balance', the API's plain sentence, and it opens Credits and billing", async () => {
    const { parseNeedsYouItem } = await import("./today");
    const item = parseNeedsYouItem({ kind: "line_renewal", id: "11111111-aaaa-4aaa-8aaa-000000000002", customer: "Balance", city: null, agent: "followup_desk", summary: "An extra line could not be renewed: there are not enough credits. Add credits so it keeps working.", at: "2026-11-26T10:00:00Z", amount_paise: null, target: { type: "billing", id: "22222222-2222-4222-8222-222222222222" } });
    expect(item.kind).toBe("line_renewal");
    expect(item.customer).toBe("Your balance");
    expect(item.summary).toMatch(/not enough credits/);
  });
});

describe("the IndiaMART key was refused (25 Nov 2026, migration 20261231992420)", () => {
  it("is read as its own kind, keeps the customer word IndiaMART and the API's sentence, and has a Lead sources target", async () => {
    const { parseNeedsYouItem } = await import("./today");
    const item = parseNeedsYouItem({ kind: "indiamart_key_expired", id: "11111111-aaaa-4aaa-8aaa-000000000003", customer: "IndiaMART", city: null, agent: "followup_desk", summary: "IndiaMART no longer accepts your key, so no new IndiaMART leads are coming in.", at: "2026-11-25T10:00:00Z", amount_paise: null, target: { type: "lead_sources", id: "11111111-aaaa-4aaa-8aaa-000000000004" } });
    expect(item.kind).toBe("indiamart_key_expired");
    expect(item.customer).toBe("IndiaMART");
    expect(item.target).toEqual({ type: "lead_sources", id: "11111111-aaaa-4aaa-8aaa-000000000004" });
  });
});

describe("follow_up_owed (C1's follow-up contract): the same row as a caller who asked for a person", () => {
  const row = { kind: "follow_up_owed", id: "11111111-1111-4111-8111-111111111111", customer: "Sample Caller", city: null, agent: "followup_desk", summary: "Asked to be called back at 5 pm.", at: "2026-12-01T05:00:00Z", amount_paise: null, target: { type: "phone_call", id: "11111111-1111-4111-8111-111111111111" } };
  it("is read as itself, strictly (it is decided in place on Today)", () => {
    expect(parseNeedsYouItem(row)).toMatchObject({ kind: "follow_up_owed", summary: "Asked to be called back at 5 pm.", target: { type: "phone_call" } });
    expect(() => parseNeedsYouItem({ ...row, target: { type: "nowhere", id: row.id } })).toThrow();
  });
});
