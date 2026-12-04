import { describe, expect, it } from "vitest";

import { parseReport } from "./tasks";

const ID = "33333333-3333-4333-8333-333333333333";
const report = (row: Record<string, unknown>, simulated = false) => ({ task_id: ID, status: "done", short_answer: "Cheapest: X", short_answer_kind: "cheapest", totals: { contacts: 1, reached: 1, positive: 1, negative: 0, unclear: 0, no_answer: 0, spent_paise: 0 }, simulated, wording: "draft", rows: [{ contact_id: ID, name: "Ravi", phone_last4: "1234", outcome: "positive", category: null, transcript: null, recording_url: null, message_status: null, ...row }] });

describe("a task call that really happened (C1's tasks.md, 11 Nov 2026)", () => {
  it("reads simulated:false and a captured._how without failing, and never draws _how as an answer", () => {
    const r = parseReport(report({ simulated: false, summary: "Quoted 395 a bag.", captured: { price: 39500, delivery: "Thursday", _how: { price: { how: "said", line: 2 }, delivery: { how: "implied", line: 4 } } } }));
    const row = r.rows[0];
    expect(row.simulated).toBe(false);
    expect(row.captured).toEqual({ price: 39500, delivery: "Thursday" });
    expect(row.how).toEqual({ price: "said", delivery: "implied" });
    expect(row.summary).toBe("Quoted 395 a bag.");
    expect(r.simulated).toBe(false);
  });
  it("a row without _how or summary reads as before; a simulated one stays simulated", () => {
    const row = parseReport(report({ simulated: true, captured: { price: 100 } }, true)).rows[0];
    expect(row.how).toBeNull();
    expect(row.summary).toBeNull();
    expect(row.simulated).toBe(true);
  });
});
