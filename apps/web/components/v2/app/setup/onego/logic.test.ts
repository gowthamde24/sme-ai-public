import { describe, expect, it } from "vitest";

import type { Knows } from "@/lib/api/assistant-knows";
import { exactValue, type SetupAnswer, type SetupDraft, type SetupField, type SetupValue } from "@/lib/api/setup-draft";

import { DAYS, fileAllowed, formOf, hoursLines, LINE_MAX, ORDER, priceOf, readForm, rowsOf, sendsOf, type Form, type Question, type Row } from "./logic";

const a = (field: SetupField, value: SetupValue) => ({ field, value, words: "w" }) as SetupAnswer;
const draft = (answers: SetupAnswer[]): SetupDraft => ({ draftId: "d", answers, missing: [] });
const fields = (answers: SetupAnswer[], saved: SetupField[] = []) => rowsOf(draft(answers), null, saved.map((field) => ({ field, value: "X", drafted: null }))).map((r) => r.question.field);
const RANGE = a("price_ranges", [{ name: "Saree", from_paise: 50_000, up_to_paise: 100_050 }]);
const ONE = a("prices", [{ name: "Blouse", paise: 45_000 }]);
const h = { open: "09:00", close: "19:00" };
const WEEK = { mon: h, tue: h, wed: h, thu: h, fri: h, sat: h, sun: null };
const NO_PRICE: Question = { field: "price_ranges", answer: null };
const rows = (...r: [string, string, string][]): Form => ({ kind: "amounts", range: true, rows: r.map(([name, from, upTo], id) => ({ id, name, from, upTo })) });

describe("the rows", () => {
  it("come in the fixed order whatever order the answers have; untold ones are asked too", () => {
    expect(fields([a("call_back_person", "Ravi"), ONE, RANGE, a("name", "X")])).toEqual([...ORDER]);
    expect(rowsOf(draft([a("town", "Y")]), null).filter((r) => r.told).map((r) => r.question.field)).toEqual(["town"]);
  });
  it("prices: both kinds are two rows, one kind is one, none is one", () => {
    const priced = (x: SetupAnswer[], saved: SetupField[] = []) => fields(x, saved).filter((f) => f.startsWith("price"));
    expect(priced([ONE, RANGE])).toEqual(["price_ranges", "prices"]);
    expect(priced([ONE])).toEqual(["prices"]);
    expect(priced([RANGE])).toEqual(["price_ranges"]);
    expect(priced([])).toEqual(["price_ranges"]);
    expect(priced([], ["prices"])).toEqual([]);
  });
  it("what is saved is not shown again, but something new for it is", () => {
    expect(fields([a("name", "X")], ["name", "town"])[0]).toBe("address_line");
    expect(rowsOf(draft([a("name", "Y")]), null, [{ field: "name", value: "X", drafted: "W" }])[0]).toMatchObject({ question: { field: "name" }, over: "changes" });
    expect(rowsOf(draft([a("name", "W")]), null, [{ field: "name", value: "X", drafted: "W" }])[0].question.field).toBe("town"); // the draft the person had corrected
  });
  it("a row the person changed takes the place of the new one, also a price of the other kind", () => {
    const [mine] = rowsOf(draft([]), null).filter((r) => r.question.field === "price_ranges");
    const kept: Row = { ...mine, told: { field: "prices", value: [{ name: "Mine", paise: 100 }] }, state: "failed" };
    expect(rowsOf(draft([ONE]), null, [], [kept]).filter((r) => r.question.field.startsWith("price"))).toEqual([{ ...kept, state: "idle" }]);
  });
});

describe("the edit boxes", () => {
  it("give back the drafted value unchanged when nothing is edited, and one the API takes", () => {
    for (const answer of [a("name", "X"), a("hours", WEEK), a("items", [{ name: "A" }, { name: "B" }]), RANGE, ONE, a("never_promise", ["no returns", "same day"])]) {
      const q = { field: answer.field, answer };
      const read = readForm(q, formOf(q));
      expect(read).toEqual({ ok: true, told: { field: answer.field, value: answer.value } });
      expect(read.ok && exactValue(read.told.field, read.told.value)).toEqual(answer.value);
    }
  });
  it("start empty when nothing was told, and an empty box is refused", () => {
    for (const field of ORDER) expect(readForm({ field, answer: null }, formOf({ field, answer: null })).ok, field).toBe(false);
  });
  it("a price nobody told: one amount is `prices`, a range is `price_ranges`", () => {
    expect(readForm(NO_PRICE, rows(["A", "1,250.50", ""], ["", "", ""]))).toEqual({ ok: true, told: { field: "prices", value: [{ name: "A", paise: 125_050 }] } });
    expect(readForm(NO_PRICE, rows(["A", "500", ""], ["B", "₹ 500", "900"]))).toEqual({ ok: true, told: { field: "price_ranges", value: [{ name: "A", from_paise: 50_000, up_to_paise: 50_000 }, { name: "B", from_paise: 50_000, up_to_paise: 90_000 }] } });
  });
  it("say what is wrong with a price, a list, a day", () => {
    const why = (q: Question, f: Form) => { const r = readForm(q, f); return r.ok ? "ok" : r.note.key.replace("og.err.", ""); };
    expect([why(NO_PRICE, rows(["", "500", ""])), why(NO_PRICE, rows(["A", "cheap", ""])), why(NO_PRICE, rows(["A", "0", ""])), why(NO_PRICE, rows(["A", "900", "500"]))]).toEqual(["row", "amount", "amount", "order"]);
    const lines = (n: number, text = "xx") => ({ kind: "lines", text: Array(n).fill(text).join("\n") }) as Form;
    expect([why({ field: "items", answer: null }, lines(51)), why({ field: "never_promise", answer: null }, lines(21)), why({ field: "never_promise", answer: null }, lines(1, "x".repeat(81)))]).toEqual(["many", "too_many", "long"]);
    const q = { field: "hours", answer: a("hours", WEEK) } as Question;
    const form = formOf(q) as Extract<Form, { kind: "hours" }>;
    expect(readForm(q, { ...form, days: { ...form.days, tue: { closed: false, open: "10:00", close: "" } } })).toEqual({ ok: false, note: { key: "og.err.hours", day: "tue" } });
    expect(why(q, { ...form, days: Object.fromEntries(DAYS.map((d) => [d, { closed: true, open: "", close: "" }])) as typeof form.days })).toBe("days");
  });
  it("say what is short or odd before it is sent", () => {
    const of = (field: SetupField, text: string) => { const r = readForm({ field, answer: null }, { kind: field === "never_promise" ? "lines" : "line", text } as Form); return r.ok ? "ok" : r.note.key.replace("og.err.", ""); };
    expect([of("town", "K"), of("town", "515671"), of("town", "ఊరు"), of("address_line", "12"), of("address_line", "Main Rd"), of("never_promise", "free delivery\nx"), of("name", "9")]).toEqual(["short.town", "short.town", "ok", "short.address_line", "ok", "short.never_promise", "ok"]);
    expect(["98480", "Ravi 2", "Ravi/Sita", "Dr. Ravi O'Neil", "లక్ష్మి", "ಲಕ್ಷ್ಮೀ", "रवि"].map((x) => of("call_back_person", x))).toEqual(["letters", "letters", "letters", "ok", "ok", "ok", "ok"]);
  });
  it("prices as shop owners write them", () => {
    for (const x of ["500", "500/-", "500 /-", "500/=", "Rs 500", "Rs.500/-", "rs500", "₹500", "₹ 500.00", "500 rupees", "౫౦౦", "५००", "೫೦೦", "రూ. 500", "रु 500", "ರೂ.500"]) expect(priceOf(x), x).toBe(50_000);
    expect(priceOf("Rs 1,25,000.50")).toBe(12_500_050);
    for (const x of ["500 600", "500-600", "cheap", "", "/-", "5k", "-500"]) expect(priceOf(x), x).toBeNull();
  });
  it("things with one amount in a mixed list are confirmed as prices", () => {
    const [s, b] = [{ name: "S", from_paise: 1, up_to_paise: 2 }, { name: "B", from_paise: 5, up_to_paise: 5 }];
    expect(sendsOf({ field: "price_ranges", value: [s, b] })).toEqual([{ field: "prices", value: [{ name: "B", paise: 5 }] }, { field: "price_ranges", value: [s] }]);
    expect(sendsOf({ field: "price_ranges", value: [b] })).toEqual([{ field: "prices", value: [{ name: "B", paise: 5 }] }]);
    expect(sendsOf({ field: "price_ranges", value: [s] })).toHaveLength(1);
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

describe("the name the assistant has without a town (C1 #1709)", () => {
  const knowsName = (name: string | null): Knows => ({ available: true, notesFit: true, items: [{ key: "name_town", known: false, summary: null, fact: name ? { kind: "name", name, town: null } : null }] });
  it("a draft that says the same name asks only the town; another name is a change; the profile is still used where knows says nothing", () => {
    const told = (k: Knows | null, answers: SetupAnswer[], profile: { name: string; town: string } | null = null) => rowsOf(draft(answers), k, [], [], profile).filter((r) => r.question.field === "name" || r.question.field === "town").map((r) => [r.question.field, r.over]);
    expect(told(knowsName("Sri Silks"), [a("name", "sri  silks"), a("town", "Guntur")])).toEqual([["town", null]]);
    expect(told(knowsName("Sri Silks"), [a("name", "Lakshmi Silks")])).toEqual([["name", "changes"], ["town", null]]);
    expect(told(knowsName(null), [a("name", "Sri Silks")], { name: "Sri Silks", town: "" })).toEqual([["town", null]]); // (the profile fallback, as before)
  });
  it("who calls back: the raw word 'team' or 'owner' of a shop that never chose is never compared as a typed name", () => {
    const person = (name: string, who?: "team" | "owner" | "name"): Knows => ({ available: true, notesFit: true, items: [{ key: "call_back", known: true, summary: null, fact: { kind: "person", name, ...(who ? { who } : {}) } }] });
    const cb = (k: Knows) => rowsOf(draft([a("call_back_person", "team")]), k).filter((r) => r.question.field === "call_back_person").map((r) => r.over);
    expect(cb(person("team"))).toEqual(["changes"]); // "team" as a typed answer is still asked: the known value is no name
    expect(cb(person("Team"))).toEqual(["changes"]);
    expect(cb(person("team", "name"))).toEqual([]); // a typed name "team" (choice name) is that name
  });
});
