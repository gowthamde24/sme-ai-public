import { afterEach, describe, expect, it, vi } from "vitest";

import { getJobQuestions, parseCopyStart, saveJobAnswers } from "@/lib/api/employee-copy";

import { checkedAnswers } from "./questions";

const T = "11111111-2222-4333-8444-555555555555";
const answer = (body: unknown) => vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } })));
afterEach(() => vi.unstubAllGlobals());

describe("questions made from the job: what goes out and what is read", () => {
  it("checks every answer again", () => {
    expect(checkedAnswers([{ code: "last_date", answer: " 15 June " }, { code: "price", item: " Tea ", rupees: 20 }])).toEqual([{ code: "last_date", answer: "15 June" }, { code: "price", item: "Tea", rupees: 20 }]);
    for (const bad of [null, [], [{}], [null], [{ code: "x y", answer: "a" }], [{ code: "a", answer: " " }], [{ code: "a", answer: "x".repeat(301) }], [{ code: "price", item: "Tea", rupees: 1.5 }], [{ code: "price", item: "Tea", rupees: 0 }], Array(4).fill({ code: "a", answer: "b" })]) expect(checkedAnswers(bad)).toBeNull();
  });
  it("reads the questions and the results", async () => {
    answer({ questions: [{ code: "last_date", kind: "text", question: "What is the last date?", example: "15 June" }] });
    expect(await getJobQuestions("t", T, "admission", "en")).toEqual([{ code: "last_date", kind: "text", question: "What is the last date?", example: "15 June" }]);
    answer({ results: [{ code: "last_date", saved: true, reason: null, calls: "yes" }, { code: "price", saved: false, reason: "list_full", calls: null }] });
    expect(await saveJobAnswers("t", T, [{ code: "last_date", answer: "15 June" }], "en")).toEqual([{ code: "last_date", saved: true, reason: null, calls: "yes" }, { code: "price", saved: false, reason: "list_full", calls: null }]);
  });
  it("an API without the switch asks nothing", () => {
    const start = { main: { id: T, name: "Vijaya", gender: "female" }, language: "te", business_type: "", gender: "male", names: { female: [], male: [] }, voices: [], rules: [] };
    expect(parseCopyStart(start).questions).toBe(false);
    expect(parseCopyStart({ ...start, questions: true }).questions).toBe(true);
  });
});
