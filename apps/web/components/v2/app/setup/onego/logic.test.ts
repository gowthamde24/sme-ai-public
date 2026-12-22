import { describe, expect, it } from "vitest";

import { exactValue, type SetupAnswer, type SetupDraft, type SetupField, type SetupValue } from "@/lib/api/setup-draft";

import { DAYS, fileAllowed, formOf, hoursLines, LINE_MAX, ORDER, questionsOf, readForm, type Form, type Question } from "./logic";

const a = (field: SetupField, value: SetupValue) => ({ field, value, words: "w" }) as SetupAnswer;
const draft = (answers: SetupAnswer[]): SetupDraft => ({ draftId: "d", answers, missing: [] });
const fields = (answers: SetupAnswer[], saved: SetupField[] = []) => questionsOf(draft(answers), new Set(saved)).map((q) => q.field);
const RANGE = a("price_ranges", [{ name: "Saree", from_paise: 50_000, up_to_paise: 100_050 }]);
const ONE = a("prices", [{ name: "Blouse", paise: 45_000 }]);
const h = { open: "09:00", close: "19:00" };
const WEEK = { mon: h, tue: h, wed: h, thu: h, fri: h, sat: h, sun: null };
const NO_PRICE: Question = { field: "price_ranges", answer: null };
const rows = (...r: [string, string, string][]): Form => ({ kind: "amounts", range: true, rows: r.map(([name, from, upTo], id) => ({ id, name, from, upTo })) });

describe("the questions", () => {
  it("come in the fixed order whatever order the answers have; untold ones are asked too", () => {
    expect(fields([a("call_back_person", "Ravi"), ONE, RANGE, a("name", "X")])).toEqual([...ORDER]);
    expect(questionsOf(draft([a("town", "Y")]), new Set()).filter((q) => q.answer).map((q) => q.field)).toEqual(["town"]);
  });
  it("prices: both kinds are two questions, one kind is one, none is one", () => {
    const priced = (x: SetupAnswer[], saved: SetupField[] = []) => fields(x, saved).filter((f) => f.startsWith("price"));
    expect(priced([ONE, RANGE])).toEqual(["price_ranges", "prices"]);
    expect(priced([ONE])).toEqual(["prices"]);
    expect(priced([RANGE])).toEqual(["price_ranges"]);
    expect(priced([])).toEqual(["price_ranges"]);
    expect(priced([], ["prices"])).toEqual([]);
  });
  it("what is saved is not asked again", () => expect(fields([a("name", "X")], ["name", "town"])[0]).toBe("address_line"));
});

describe("the edit boxes", () => {
  it("give back the drafted value unchanged when nothing is edited, and one the API takes", () => {
    for (const answer of [a("name", "X"), a("hours", WEEK), a("items", [{ name: "A" }, { name: "B" }]), RANGE, ONE, a("never_promise", ["no returns", "same day"])]) {
      const q = { field: answer.field, answer };
      const read = readForm(q, formOf(q));
      expect(read).toEqual({ ok: true, field: answer.field, value: answer.value });
      expect(read.ok && exactValue(read.field, read.value)).toEqual(answer.value);
    }
  });
  it("start empty when nothing was told, and an empty box is refused", () => {
    for (const field of ORDER) expect(readForm({ field, answer: null }, formOf({ field, answer: null })).ok, field).toBe(false);
  });
  it("a price nobody told: one amount is `prices`, a range is `price_ranges`", () => {
    expect(readForm(NO_PRICE, rows(["A", "1,250.50", ""], ["", "", ""]))).toEqual({ ok: true, field: "prices", value: [{ name: "A", paise: 125_050 }] });
    expect(readForm(NO_PRICE, rows(["A", "500", ""], ["B", "₹ 500", "900"]))).toEqual({ ok: true, field: "price_ranges", value: [{ name: "A", from_paise: 50_000, up_to_paise: 50_000 }, { name: "B", from_paise: 50_000, up_to_paise: 90_000 }] });
  });
  it("say what is wrong with a price, a list, a day", () => {
    const why = (q: Question, f: Form) => { const r = readForm(q, f); return r.ok ? "ok" : r.why; };
    expect([why(NO_PRICE, rows(["", "500", ""])), why(NO_PRICE, rows(["A", "cheap", ""])), why(NO_PRICE, rows(["A", "0", ""])), why(NO_PRICE, rows(["A", "900", "500"]))]).toEqual(["row", "amount", "amount", "order"]);
    const lines = (n: number, text = "xx") => ({ kind: "lines", text: Array(n).fill(text).join("\n") }) as Form;
    expect([why({ field: "items", answer: null }, lines(51)), why({ field: "never_promise", answer: null }, lines(21)), why({ field: "never_promise", answer: null }, lines(1, "x".repeat(81)))]).toEqual(["many", "many", "long"]);
    const q = { field: "hours", answer: a("hours", WEEK) } as Question;
    const form = formOf(q) as Extract<Form, { kind: "hours" }>;
    expect(readForm(q, { ...form, days: { ...form.days, tue: { closed: false, open: "10:00", close: "" } } })).toEqual({ ok: false, why: "hours", day: "tue" });
    expect(why(q, { ...form, days: Object.fromEntries(DAYS.map((d) => [d, { closed: true, open: "", close: "" }])) as typeof form.days })).toBe("days");
  });
  it("one line is at most what the API takes", () => {
    for (const [f, max] of Object.entries(LINE_MAX) as [SetupField, number][]) expect([exactValue(f, "x".repeat(max)) !== null, exactValue(f, "x".repeat(max + 1))], f).toEqual([true, null]);
  });
});

it("hours in words: days that are alike together, a closed day named", () => {
  expect(hoursLines(WEEK, (k) => k.replace("sv6.hours.", ""))).toEqual(["mon–sat 09:00–19:00", "sun closed"]);
});
it("the kinds of file", () => {
  expect(["jpg", "gif", "pdf", "xlsx", "csv", "docx", "txt"].every(fileAllowed)).toBe(true);
  expect(["heic", "exe", "", "image/jpeg"].some(fileAllowed)).toBe(false);
});
