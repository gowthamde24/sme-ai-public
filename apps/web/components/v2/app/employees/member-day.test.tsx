import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({ default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a> }));

import { wordsFor } from "@/i18n/app-words";
import { parseMembers } from "@/lib/ai-team/members";
import { parseEmployee } from "@/lib/api/employees";

import { EmployeeList } from "./EmployeeList";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});
const words = wordsFor("en", ["emp.", "outcome.cat."]);
const ID = "33333333-3333-4333-8333-333333333333";
const emp = parseEmployee({ id: ID, name: "Vani", role_code: "receptionist", status: "on", is_default: true, languages: ["te"], calls_today: 7 });
const days = parseMembers({ members: [{ id: ID, did_today: { calls: 7, answered: 5, interested: 2, minutes: 11 }, last_outcomes: [{ at: "2026-12-09T05:00:00Z", direction: "inbound", state: "completed", category: "interested", seconds: 61, call_id: null }, { at: "2026-12-09T04:00:00Z", direction: "outbound", state: "no_answer", category: null, seconds: null, call_id: null }] }] });
const draw = (d: typeof days) => render(<EmployeeList employees={[emp]} limit={1} words={words} base="/b" actions={null} canAdd={false} days={d} />);

describe("an AI team member's card shows what it did today (C1's /ai-team/members)", () => {
  it("the numbers of the day and the last calls in words with the time (India time)", () => {
    vi.useFakeTimers({ now: new Date("2026-12-09T08:00:00Z"), toFake: ["Date"] });
    draw(days);
    expect(document.querySelector('[data-part="emp-today"]')).toHaveTextContent("Today: 7 calls · 5 answered · 2 interested · 11 min");
    const rows = [...document.querySelectorAll('[data-part="emp-last"] li')].map((e) => e.textContent);
    expect(rows).toEqual(["Incoming · Interested10:30 am", "Outgoing · No answer9:30 am"]);
  });
  it("a call of another day says its day, and a call's 'Visit booked' reads 'Visit asked for' (app audit A1, item 19 and 'Visit asked for')", () => {
    vi.useFakeTimers({ now: new Date("2026-12-22T08:00:00Z"), toFake: ["Date"] });
    draw(parseMembers({ members: [{ id: ID, did_today: { calls: 1, answered: 1, interested: 0, minutes: 1 }, last_outcomes: [{ at: "2026-12-19T12:44:00Z", direction: "inbound", state: "completed", category: "visit_booked", seconds: 61, call_id: null }] }] }));
    expect([...document.querySelectorAll('[data-part="emp-last"] li')].map((e) => e.textContent)).toEqual(["Incoming · Visit asked for19 Dec, 6:14 pm"]);
  });
  it("without the read (null), or a member with no calls, the card is as it was", () => {
    draw(null);
    expect(document.querySelector('[data-part="emp-today"]')).toBeNull();
    expect(document.body).toHaveTextContent("7 calls today");
    cleanup();
    draw(parseMembers({ members: [{ id: ID, did_today: { calls: 0, answered: 0, interested: 0, minutes: 0 }, last_outcomes: [] }] }));
    expect(document.querySelector('[data-part="emp-today"]')).toBeNull();
  });
});
