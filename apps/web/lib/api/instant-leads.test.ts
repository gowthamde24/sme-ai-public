import { describe, expect, it, vi } from "vitest";

import { parseActivity, parseQueue, parseSummary } from "./instant-leads";

const id = "11111111-1111-4111-8111-111111111111";
const src = (key: string, over = {}) => ({ key, state: "connected", count_7d: 1, count_total: 2, last_at: null, ...over });
const summary = { sources: ["all", "meta_ads", "website"].map((k) => src(k)), queue: { waiting_first_call: 3, needs_retry: 1 }, calling: { mode: "off", rule_on: true } };
const arrival = { id, lead_id: id, name: null, source: "website", source_tag: "website_form", kind: "repeat", received_at: "2026-12-01T05:00:00Z", message: null, call: { state: "stopped", at: null, result: null, reason: "something_new" } };

describe("Instant leads: the API's answers (instant-leads.md)", () => {
  it("summary: the contract's order, 'All' must be there, and a calling word it does not know claims nothing", () => {
    const s = parseSummary({ ...summary, sources: [...summary.sources].reverse(), calling: { mode: "live", rule_on: false } });
    expect(s.sources.map((x) => x.key)).toEqual(["all", "meta_ads", "website"]);
    expect([s.mode, s.ruleOn, s.waitingFirstCall]).toEqual([null, false, 3]);
    expect(() => parseSummary({ ...summary, sources: [src("website")] })).toThrow();
  });
  it("activity: an unknown stop reason reads as plain 'not being called', an unknown source as Other, and one bad row does not take the list", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const p = parseActivity({ items: [arrival, { ...arrival, source: "tiktok" }, { id: "x" }], next_cursor: "c" });
    expect(p.items.map((a) => [a.source, a.repeat, a.call.reason])).toEqual([["website", true, null], ["other", true, null]]);
    expect(p.nextCursor).toBe("c");
    expect(() => parseActivity({ items: "no" })).toThrow();
  });
  it("queue: a new reason for waiting still reads as waiting", () => {
    const q = { lead_id: id, name: "A", source: "portals", received_at: "2026-12-01T05:00:00Z", group: "waiting_first_call", due_at: "2026-12-01T05:10:00Z", attempts: 0, last_result: null, held: "new_reason" };
    expect(parseQueue({ items: [q, { ...q, held: null }], next_cursor: null }).items.map((x) => x.held)).toEqual(["other", null]);
  });
});
