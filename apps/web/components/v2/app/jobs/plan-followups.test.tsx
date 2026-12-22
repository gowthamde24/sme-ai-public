import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { parsePlan } from "@/lib/api/jobs-parse";
import { WIRE_PLANS } from "@/lib/jobs/fixtures";

import { PlanCard, type PlanCardState } from "./PlanCard";

afterEach(cleanup);
const words = appDict("en") as Record<string, string>;
const IDLE: PlanCardState = { starting: false, testing: false, swapping: false, note: null, error: null, waiting: null, quiet: false };
const wire = { ...Object.values(WIRE_PLANS)[0], who: { basis: { code: "consented_messages", params: {} }, total: 195, eligible: 195, excluded: [] }, says: [{ language: "en", channel: "whatsapp", text: "Hi Ravi! Are you still looking?" }], when: { start: "after_ok", from: "09:00", to: "21:00", days: ["mon", "tue", "wed", "thu", "fri", "sat", "sun"], pace_per_hour: 0 }, cost: { minutes: 0, minutes_included: 60, minutes_used: 0, rupees: null, messages: { count: 195, rupees: null, included: true } }, blockers: [] };
const card = (kind?: string) => {
  render(<PlanCard plan={parsePlan({ ...wire, ...(kind ? { kind } : {}) })} words={words} base="/app/tenants/t" state={IDLE} onStart={vi.fn()} onChange={vi.fn()} onSwap={vi.fn()} onTest={vi.fn()} onSearch={vi.fn()} />);
  return document.body.textContent ?? "";
};

describe("the plan card promises only what the team member does (C1, 21 Dec 2026)", () => {
  it("the follow-up helper only prepares messages: its card says that the shop sends them, with no number of messages and no sending hours", () => {
    const text = card("followups");
    expect(text).toContain("You read it and send it yourself. Nothing goes out by itself.");
    expect(text).toContain("195 who said yes to messages.");
    expect(text).toContain("each time a customer is due");
    expect(text).not.toMatch(/195 messages|9 am|9 pm|Messages: included|never writes outside/);
  });
  it("the visit booker names no list and no number of messages: it reminds people who have booked", () => {
    const text = card("store_visits");
    expect(text).toContain("Customers who ask for a visit.");
    expect(text).toContain("reminds them before the visit. It never writes outside 9 am to 9 pm.");
    expect(text).not.toMatch(/195|Messages: included/);
  });
  it("the cost of a team member that calls: what each call costs, never 'free minutes' where the plan has none, never '0 calls' (the owner's card, 21 Dec 2026)", () => {
    const calls = (cost: Record<string, unknown>, eligible = 0) => {
      cleanup();
      render(<PlanCard plan={parsePlan({ ...wire, says: [{ language: "en", channel: "call", text: "Hello" }], who: { basis: { code: "enquired_calls", params: { days: 7 } }, total: eligible, eligible, excluded: [] }, cost: { ...wire.cost, messages: undefined, minutes_included: 0, ...cost } })} words={words} base="/app/tenants/t" state={IDLE} onStart={vi.fn()} onChange={vi.fn()} onSwap={vi.fn()} onTest={vi.fn()} onSearch={vi.fn()} />);
      return document.body.textContent ?? "";
    };
    expect(calls({ rupees_per_minute: 5 })).toContain("Each call costs about ₹5 a minute, from your balance.");
    expect(calls({})).toContain("Each call is paid from your balance, by the minute.");
    for (const said of [calls({ rupees_per_minute: 5 }), calls({})]) expect(said).not.toMatch(/free (call )?minutes|0 calls/);
    expect(calls({ minutes: 6, rupees: 30, rupees_per_minute: 5 }, 4)).toMatch(/Costs about 30 credits\. ?4 calls\. Each call costs about ₹5 a minute/);
    expect(calls({ minutes_included: 60 })).toContain("Each call uses your free minutes first.");
  });
  it("no lead source is connected: the reason and the way to connect one, no Start", () => {
    render(<PlanCard plan={parsePlan({ ...wire, kind: "speed_to_lead", blockers: [{ code: "no_lead_source" }] })} words={words} base="/app/tenants/t" state={IDLE} onStart={vi.fn()} onChange={vi.fn()} onSwap={vi.fn()} onTest={vi.fn()} onSearch={vi.fn()} />);
    expect(document.querySelector('[data-part="plan-blocked"]')?.textContent).toContain("No enquiry can arrive yet");
    expect(document.querySelector('[data-part="plan-blocked"] a')?.getAttribute("href")).toBe("/app/tenants/t/lead-sources");
    expect(document.querySelector('[data-action="start"]')).toBeNull();
  });
  it("a Test button only when the API says that a test can be placed; without the word there is none", () => {
    const draw = (said: Record<string, unknown>) => render(<PlanCard plan={parsePlan({ ...wire, test_available: undefined, ...said })} words={words} base="/app/tenants/t" state={IDLE} onStart={vi.fn()} onChange={vi.fn()} onSwap={vi.fn()} onTest={vi.fn()} onSearch={vi.fn()} />);
    draw({ test_available: true });
    expect(document.querySelector('[data-action="test"]')).not.toBeNull();
    for (const said of [{}, { test_available: false }, { test_available: "yes" }]) {
      cleanup();
      draw(said);
      expect(document.querySelector('[data-action="test"]')).toBeNull();
      expect(document.querySelector('[data-action="start"]')).not.toBeNull();
    }
  });
  it("an offer, which is really sent, and an API that does not say which one it is, keep the count", () => {
    expect(card("offers")).toMatch(/195 messages/);
    cleanup();
    expect(card()).toMatch(/195 messages/);
    expect(parsePlan({ ...wire, kind: "something_new" }).kind).toBeUndefined();
  });
});

describe("an empty 'What it says' (C1 #1709)", () => {
  it("a plan with no words, or only blank ones, draws no What it says box (never an empty quote)", () => {
    for (const says of [[], [{ language: "en", channel: "whatsapp", text: "  " }]]) {
      render(<PlanCard plan={parsePlan({ ...wire, kind: "followups", says })} words={words} base="/app/tenants/t" state={IDLE} onStart={vi.fn()} onChange={vi.fn()} onSwap={vi.fn()} onTest={vi.fn()} onSearch={vi.fn()} />);
      expect(document.querySelector('[data-part="plan-says"]')).toBeNull();
      expect(document.body.textContent).not.toContain("“”");
      cleanup();
    }
    card("followups");
    expect(document.querySelector('[data-part="plan-says"]')).toHaveTextContent("Hi Ravi! Are you still looking?");
  });
});
