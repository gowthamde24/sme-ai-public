import { describe, expect, it } from "vitest";

import { parseJobsWeek } from "./jobs-week";

const A = "11111111-1111-4111-8111-111111111111";
const B = "22222222-2222-4222-8222-222222222222";
describe("jobs this week (C1's jobs-week.md)", () => {
  it("keeps calls and visits per job; null means the job has no such thing and is never turned into 0", () => {
    const m = parseJobsWeek({ days: 7, items: [{ id: A, kind: "speed_to_lead", calls: 10, visits: 2, cost: null, numbers: { called: 10 } }, { id: B, kind: "answer_calls", calls: 7, visits: null, cost: null, numbers: {} }] });
    expect(m.get(A)).toEqual({ calls: 10, visits: 2 });
    expect(m.get(B)).toEqual({ calls: 7, visits: null });
  });
  it("a job with neither number is left out; rows that are not rows, bad ids or negative counts are ignored; no list is no numbers", () => {
    expect(parseJobsWeek({ items: [{ id: A, calls: null, visits: null }, { id: "x", calls: 3 }, "no", { id: B, calls: -1, visits: 1.5 }] }).size).toBe(0);
    for (const bad of [null, [], {}, { items: "no" }]) expect(parseJobsWeek(bad).size).toBe(0);
  });
});
