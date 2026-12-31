import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { parseSimulations } from "@/lib/api/campaigns";
import { ApiRequestError } from "@/lib/api/client";

import { campaignRefusalOf } from "../../../../app/app/tenants/[tenantId]/campaigns/campaign-refusals";
import { ResultsView } from "./ResultsView";

const ID = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const ROW = (n: number, over: Record<string, unknown> = {}) => ({ id: ID(n), kind: "exam", contact_id: ID(100 + n), contact_name: `Parent ${n}`, language: "te", text: `Exams from 5 January ${n}`, made_at: "2026-12-30T10:00:00Z", ...over });
const WORDS: Record<string, string> = {
  "camp.sim.title": "Simulated, nothing was sent", "camp.sim.sub": "Demo: {n} messages as they would have read.", "camp.sim.unknown": "A parent", "camp.sim.nowords": "The words are never kept.", "camp.sim.more": "and {n} more",
  "camp.res.people": "People", "camp.res.sent": "Sent", "camp.res.delivered": "Delivered", "camp.res.read": "Read", "camp.res.replied": "Replied", "camp.res.paid": "Paid", "camp.res.steps": "Steps", "camp.res.none": "Nothing yet",
};
const RESULTS = { recipients: 3, replied: 0, by_state: {}, by_reason: {}, by_day: [], closed: {}, calls: {}, paid_after_reminder: { recipients: 0, amount_paise: 0 } } as never;

describe("what a demo business would have sent (a separate list, never a state of the outbox)", () => {
  it("reads C1's answer: a campaign's text, a marks or absence row without any", () => {
    const rows = parseSimulations({ items: [ROW(1), ROW(2, { kind: "marks", text: null, contact_name: null, contact_id: null, language: null })] });
    expect(rows).toHaveLength(2);
    expect(rows[0]).toMatchObject({ kind: "exam", contact_name: "Parent 1", language: "te", text: "Exams from 5 January 1" });
    expect(rows[1]).toMatchObject({ kind: "marks", text: null, contact_name: null, contact_id: null });
  });
  it("leaves out a row that is not the contract's shape (like every list of the app) and refuses an answer with no list", () => {
    expect(parseSimulations({ items: [{ ...ROW(1), made_at: "yesterday" }, ROW(2)] }).map((r) => r.id)).toEqual([ID(2)]);
    expect(() => parseSimulations({ rows: [] })).toThrow();
  });
  it("the results page says 'Simulated, nothing was sent' and shows each message; marks words are never invented", () => {
    render(<ResultsView results={RESULTS} words={WORDS} simulations={parseSimulations({ items: [ROW(1), ROW(2, { kind: "marks", text: null })] })} />);
    const box = screen.getByRole("heading", { name: "Simulated, nothing was sent" }).closest("section") as HTMLElement;
    expect(box).toHaveTextContent("Demo: 2 messages");
    expect(within(box).getByText("Exams from 5 January 1")).toBeInTheDocument();
    expect(within(box).getByText("The words are never kept.")).toBeInTheDocument();
    expect(box).toHaveTextContent("Parent 1 · TE");
  });
  it("shows twenty and says how many more; a real business (no simulations) has no such box", () => {
    const many = parseSimulations({ items: Array.from({ length: 25 }, (_, i) => ROW(i + 1)) });
    const { rerender } = render(<ResultsView results={RESULTS} words={WORDS} simulations={many} />);
    expect(document.querySelectorAll("[data-simulated]")).toHaveLength(20);
    expect(screen.getByText("and 5 more")).toBeInTheDocument();
    rerender(<ResultsView results={RESULTS} words={WORDS} />);
    expect(screen.queryByText("Simulated, nothing was sent")).toBeNull();
  });
  it("'not available yet' for a real business has its own sentence, not the generic state one", () => {
    expect(campaignRefusalOf(new ApiRequestError(409, "not_available_yet", "x")).key).toBe("camp.err.notavailable");
  });
});

import { parseRecipients } from "@/lib/api/campaigns";

describe("a demo campaign's recipients", () => {
  const rec = (status: string) => ({ id: ID(1), seq: 1, contact_id: ID(2), contact_name: "Parent", due_date: "2026-12-31", amount_paise: null, reference: null, closed_reason: null, promised_on: null, steps: [{ step_no: 1, scheduled_for: "2026-12-30T10:00:00Z", status, reason: null }] });
  it("reads the new step state, and a state not known yet never fails the page", () => {
    expect(parseRecipients([rec("simulated")])[0].steps[0].status).toBe("simulated");
    expect(parseRecipients([rec("planned")])[0].steps[0].status).toBe("planned");
    expect(parseRecipients([rec("something_new")])[0].steps[0].status).toBe("unknown");
  });
});
