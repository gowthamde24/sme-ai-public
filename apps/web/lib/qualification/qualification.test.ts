import { describe, expect, it } from "vitest";

import { checkQualification, opsFor, parseQualification, type Qualification } from "./types";

const DOC: Qualification = {
  questions: [
    { key: "bhk", text: "Which size of home are you looking for?", type: "choice", options: ["1 BHK", "2 BHK", "3 BHK", "4 BHK"] },
    { key: "budget", text: "What is your budget in lakh rupees?", type: "number", unit: "lakh", min: 0, max: 5000 },
    { key: "soon", text: "Can you visit this week?", type: "yesno" },
    { key: "area", text: "Which area do you prefer?", type: "text" },
  ],
  rule: { match: "all", conditions: [{ question: "bhk", op: "in", value: ["2 BHK", "3 BHK"] }, { question: "budget", op: "at_least", value: 50 }] },
};

describe("the job's questions as the API sends them", () => {
  it("reads the contract's own example, with and without a rule; anything not in its shape is null (no card, no guess)", () => {
    expect(parseQualification({ ...DOC, limits: { max_questions: 8 } })).toEqual(DOC);
    expect(parseQualification({ questions: [], rule: null })).toEqual({ questions: [], rule: null });
    expect(parseQualification(null)).toBeNull();
    expect(parseQualification({ questions: [{ key: "Bad Key", text: "x", type: "text" }] })).toBeNull();
    expect(parseQualification({ questions: [{ key: "a", text: "xx", type: "weird" }] })).toBeNull();
    expect(parseQualification({ questions: [], rule: { match: "most", conditions: [] } })).toBeNull();
  });
});

describe("what the form may send (the contract's closed form, said before the API is asked)", () => {
  it("passes the example and trims the texts and the options; no questions clears the document", () => {
    const ok = checkQualification({ ...DOC, questions: [{ ...DOC.questions[0], text: "  Which size?  ", options: [" 1 BHK ", "", "2 BHK", " 3 BHK "] }, ...DOC.questions.slice(1)] });
    expect(ok.ok && ok.doc?.questions[0]).toMatchObject({ text: "Which size?", options: ["1 BHK", "2 BHK", "3 BHK"] });
    expect(checkQualification({ questions: [], rule: null })).toEqual({ ok: true, doc: null });
    expect(checkQualification(null)).toEqual({ ok: true, doc: null });
  });
  it("refuses more than 8 questions, a short or long text, too few or too many or repeated or long options, a long unit, a backwards range", () => {
    const q = (over: object) => ({ questions: [{ key: "a", text: "A question", type: "text", ...over }], rule: null });
    expect(checkQualification({ questions: Array.from({ length: 9 }, (_, i) => ({ key: `k${i}`, text: "Why not", type: "yesno" })) })).toMatchObject({ ok: false, problem: "too_many_questions" });
    expect(checkQualification(q({ text: "x" }))).toMatchObject({ ok: false, problem: "text_short", at: 0 });
    expect(checkQualification(q({ text: "x".repeat(161) }))).toMatchObject({ ok: false, problem: "text_long" });
    expect(checkQualification(q({ type: "choice", options: ["only one"] }))).toMatchObject({ ok: false, problem: "options_few" });
    expect(checkQualification(q({ type: "choice", options: Array.from({ length: 9 }, (_, i) => `o${i}`) }))).toMatchObject({ ok: false, problem: "options_many" });
    expect(checkQualification(q({ type: "choice", options: ["a", "A"] }))).toMatchObject({ ok: false, problem: "options_same" });
    expect(checkQualification(q({ type: "choice", options: ["a", "x".repeat(41)] }))).toMatchObject({ ok: false, problem: "option_long" });
    expect(checkQualification(q({ type: "number", unit: "x".repeat(13) }))).toMatchObject({ ok: false, problem: "unit_long" });
    expect(checkQualification(q({ type: "number", min: 10, max: 5 }))).toMatchObject({ ok: false, problem: "range" });
    expect(checkQualification({ questions: [{ key: "a", text: "One", type: "text" }, { key: "a", text: "Two", type: "text" }] })).toMatchObject({ ok: false, problem: "key", at: 1 });
  });
  it("a rule uses only the questions that exist, an operator that fits the type and a value that fits the question", () => {
    const rule = (c: object) => ({ ...DOC, rule: { match: "any", conditions: [c] } });
    expect(checkQualification(rule({ question: "nope", op: "equals", value: "x" }))).toMatchObject({ ok: false, problem: "condition_question" });
    expect(checkQualification(rule({ question: "soon", op: "at_least", value: 1 }))).toMatchObject({ ok: false, problem: "condition_op" });
    expect(checkQualification(rule({ question: "bhk", op: "in", value: ["5 BHK"] }))).toMatchObject({ ok: false, problem: "condition_value" });
    expect(checkQualification(rule({ question: "budget", op: "at_most", value: "lots" }))).toMatchObject({ ok: false, problem: "condition_value" });
    expect(checkQualification(rule({ question: "soon", op: "equals", value: true })).ok).toBe(true);
    expect(checkQualification(rule({ question: "bhk", op: "in", value: ["3 bhk"] })).ok).toBe(true); // words are compared without case
    expect(checkQualification({ ...DOC, rule: { match: "all", conditions: Array.from({ length: 9 }, () => ({ question: "soon", op: "equals", value: true })) } })).toMatchObject({ ok: false, problem: "too_many_conditions" });
  });
  it("the operators of each type are the contract's table (yes/no only equals; a choice or text never at_least)", () => {
    expect(opsFor("yesno")).toEqual(["equals"]);
    expect(opsFor("choice")).not.toContain("at_least");
    expect(opsFor("number")).toContain("at_most");
  });
});
