import { describe, expect, it } from "vitest";

import { EMPTY, MESSAGE_LANGS, QUESTIONS, addDays, bubble, check, clock12, compose, nameOf, plan, realDay, whenProblem, type Fields, type MessageKind } from "./school-message";

const F = (o: Partial<Fields>): Fields => ({ ...EMPTY, ...o });
const EXAM = F({ title: "Term 2", first: "2027-01-05", last: "2027-01-16" });

describe("the questions of each kind", () => {
  it("only the questions of that kind (and a fee reminder none)", () => {
    expect(QUESTIONS.exam).toEqual(["title", "first", "last", "note"]);
    expect(QUESTIONS.event).toEqual(["title", "first", "time", "place"]);
    expect(QUESTIONS.holiday).toEqual(["title", "first", "last", "resume"]);
    expect(QUESTIONS.ptm).toEqual(["first", "time", "place", "teacher"]);
    expect(QUESTIONS.info).toEqual(["note", "link", "first"]);
    expect(QUESTIONS.fee_due).toEqual([]);
  });
  it("required answers, a last day not before the first, a time in 24 hours", () => {
    expect(check("exam", F({}))).toEqual({ title: "required", first: "required", last: "required" });
    expect(check("exam", F({ ...EXAM, last: "2027-01-04" }))).toEqual({ last: "order" });
    expect(check("event", F({ title: "Annual day", first: "2027-02-01", time: "25:00" }))).toEqual({ time: "time" });
    expect(check("ptm", F({ first: "2027-02-01", time: "10:00" }))).toEqual({});
    expect(check("fee_due", F({}))).toEqual({});
    expect(check("exam", F({ ...EXAM, first: "5 Jan" }))).toMatchObject({ first: "day" });
  });
  it("the information: 300 characters, no link inside the text, one https link, no shortener", () => {
    expect(check("info", F({ note: "x".repeat(301) }))).toEqual({ note: "too_long" });
    expect(check("info", F({ note: "see https://a.example" }))).toEqual({ note: "link_in_text" });
    expect(check("info", F({ note: "Bring a notebook", link: "http://a.example" }))).toEqual({ link: "link_https" });
    expect(check("info", F({ note: "Bring a notebook", link: "https://bit.ly/x" }))).toEqual({ link: "link_short" });
    expect(check("info", F({ note: "Bring a notebook", link: "https://forms.example.org/q7" }))).toEqual({});
  });
});

describe("the message as a parent reads it, in each language", () => {
  const KINDS: [MessageKind, Fields][] = [["exam", EXAM], ["event", F({ title: "Annual day", first: "2027-02-01", time: "10:30", place: "the school hall" })], ["holiday", F({ title: "Pongal", first: "2027-01-14", last: "2027-01-16" })], ["ptm", F({ first: "2027-02-06", time: "10:00", teacher: "Ms Rao" })], ["info", F({ note: "Bring a colour pencil box", link: "https://forms.example.org/q7", first: "2027-02-10" })], ["fee_due", F({})]];
  it("every kind has a text in all four languages, signed with the school's name, no template word left over", () => {
    for (const [k, f] of KINDS) for (const lang of MESSAGE_LANGS) {
      const t = compose(k, f, lang, "Class 5");
      expect(t, `${k} ${lang}`).toContain("{{business}}");
      expect(t, `${k} ${lang}`).not.toMatch(/undefined|\[object|\{\s*[a-z_]+\s*\}(?!\})/);
    }
  });
  it("the exam text says the first day and the timetable note, or else the last exam day", () => {
    expect(compose("exam", F({ ...EXAM, note: "on the notice board" }), "en", "Class 5")).toBe("Hello, Class 5: Term 2 exams start on 5 January. The timetable: on the notice board. All the best! – {{business}}");
    expect(compose("exam", EXAM, "en")).toContain("The last exam is on 16 January.");
  });
  it("a holiday says the month once ('from 14 to 16 January'); 'Classes start again on ...' only when the school entered that day", () => {
    expect(compose("holiday", F({ title: "Pongal", first: "2027-01-14", last: "2027-01-16" }), "en")).toBe("Hello, the school is closed from 14 to 16 January for Pongal. – {{business}}");
    expect(compose("holiday", F({ title: "Pongal", first: "2027-01-14", last: "2027-01-16", resume: "2027-01-18" }), "en")).toBe("Hello, the school is closed from 14 to 16 January for Pongal. Classes start again on 18 January. – {{business}}");
    expect(compose("holiday", F({ title: "Winter", first: "2027-01-30", last: "2027-02-02" }), "en")).toContain("from 30 January to 2 February");
    expect(compose("holiday", F({ title: "Diwali", first: "2027-11-02" }), "en")).toBe("Hello, the school is closed on 2 November for Diwali. – {{business}}");
    for (const lang of ["te", "hi", "kn"] as const) expect(compose("holiday", F({ title: "Pongal", first: "2027-01-14", last: "2027-01-16" }), lang)).not.toMatch(/17|Classes start/);
  });
  it("Hindi says the hour in Hindi ('सुबह 10 बजे'), never '10 am बजे'", () => {
    const t = compose("event", F({ title: "Annual day", first: "2027-02-01", time: "10:00" }), "hi");
    expect(t).toContain("सुबह 10 बजे");
    expect(t).not.toMatch(/\bam\b|\bpm\b/);
    expect(compose("ptm", F({ first: "2027-02-01", time: "14:30" }), "hi")).toContain("दोपहर 2:30 बजे");
  });
  it("every free field is checked on the server too: no marks, no { } (a blank of ours), real days only, no day that has gone by", () => {
    expect(check("info", F({ note: "Maths marks are out" }))).toEqual({ note: "marks" });
    expect(check("event", F({ title: "Hi {{name}}", first: "2027-02-01", time: "10:00" }))).toEqual({ title: "braces" });
    expect(check("event", F({ title: "Day", first: "2027-02-01", time: "10:00", place: "Hall {x}" }))).toEqual({ place: "braces" });
    expect(check("exam", F({ title: "Term 2", first: "2027-02-31", last: "2027-03-02" }))).toEqual({ first: "day" });
    expect(realDay("2028-02-29")).toBe(true);
    expect(realDay("2027-02-29")).toBe(false);
    expect(check("event", F({ title: "Day", first: "2026-12-30", time: "10:00" }), "2026-12-31")).toEqual({ first: "past" });
    expect(check("event", F({ title: "Day", first: "2026-12-31", time: "10:00" }), "2026-12-31")).toEqual({});
    expect(check("exam", F({ title: "T", first: "2026-12-20", last: "2027-01-03" }), "2026-12-31")).toEqual({}); // (already started, still on)
    expect(check("exam", F({ title: "T", first: "2026-12-20", last: "2026-12-28" }), "2026-12-31")).toEqual({ last: "past" });
    expect(check("holiday", F({ title: "X", first: "2027-01-14", last: "2027-01-16", resume: "2027-01-15" }))).toEqual({ resume: "resume" });
  });
  it("when: a day that has gone by, and a day after the event, are refused in words; 'now' inside the quiet hours that would cross the event day too", () => {
    const ev = F({ title: "Annual day", first: "2027-01-10", time: "10:00" });
    const at = (day: string, h: number) => ({ day, minutes: h * 60 });
    expect(whenProblem("event", ev, { mode: "day", day: "2027-01-05", time: "10:00", remind: false }, at("2027-01-02", 12))).toBeNull();
    expect(whenProblem("event", ev, { mode: "day", day: "2027-01-01", time: "10:00", remind: false }, at("2027-01-02", 12))).toBe("past");
    expect(whenProblem("event", ev, { mode: "day", day: "2027-01-02", time: "10:00", remind: false }, at("2027-01-02", 12))).toBe("past");
    expect(whenProblem("event", ev, { mode: "day", day: "2027-01-11", time: "10:00", remind: false }, at("2027-01-02", 12))).toBe("after");
    expect(whenProblem("event", ev, { mode: "now", day: "", time: "", remind: false }, at("2027-01-10", 22))).toBe("after"); // (at 22:00 it waits for 9 am next day: after the event)
    // a series or a holiday that has already started is fine while its last day is ahead; one that is over is not
    const ex = F({ title: "Term 2", first: "2026-12-20", last: "2027-01-10" });
    expect(whenProblem("exam", ex, { mode: "now", day: "", time: "", remind: false }, at("2026-12-31", 12))).toBeNull();
    expect(whenProblem("holiday", F({ title: "X", first: "2026-12-25", last: "2027-01-02" }), { mode: "now", day: "", time: "", remind: false }, at("2026-12-31", 12))).toBeNull();
    expect(whenProblem("exam", ex, { mode: "now", day: "", time: "", remind: false }, at("2027-01-11", 12))).toBe("after");
    // an event the same day: the message must go before it starts
    const ev8 = F({ title: "Day", first: "2027-01-10", time: "08:00" });
    expect(whenProblem("event", ev8, { mode: "day", day: "2027-01-10", time: "07:00", remind: false }, at("2027-01-02", 12))).toBe("late"); // (07:00 waits for 09:00: after the 08:00 start)
    expect(whenProblem("event", ev8, { mode: "day", day: "2027-01-10", time: "10:00", remind: false }, at("2027-01-02", 12))).toBe("afterstart"); // (08:00 event, sending at 10:00 the same day: it has not begun, the chosen time is after the start)
    expect(whenProblem("event", ev8, { mode: "day", day: "2027-01-10", time: "15:00", remind: false }, at("2027-01-10", 7))).toBe("afterstart");
    expect(whenProblem("event", ev8, { mode: "day", day: "2027-01-10", time: "15:00", remind: false }, at("2027-01-10", 9))).toBe("started"); // (09:00 now: it began at 08:00)
    expect(whenProblem("event", ev8, { mode: "now", day: "", time: "", remind: false }, at("2027-01-10", 10))).toBe("started"); // (10:00 now, it began at 08:00)
    expect(whenProblem("event", ev8, { mode: "now", day: "", time: "", remind: false }, at("2027-01-09", 21))).toBe("late"); // (21:00 the evening before: waits for 9 am)
    expect(whenProblem("event", ev8, { mode: "day", day: "2027-01-09", time: "10:00", remind: false }, at("2027-01-02", 12))).toBeNull();
    expect(whenProblem("event", F({ ...ev8, time: "15:00" }), { mode: "day", day: "2027-01-10", time: "10:00", remind: false }, at("2027-01-02", 12))).toBeNull();
    expect(check("info", F({ note: "Read it", link: "https://example.org/{x}" }))).toEqual({ link: "braces" });
    expect(whenProblem("fee_due", EMPTY, { mode: "day", day: "", time: "10:00", remind: false }, at("2027-01-02", 12))).toBeNull();
  });
  it("an event and a meeting say the time in 12 hours and the place when given", () => {
    expect(compose("event", KINDS[1][1], "en")).toBe("Hello, Annual day is on 1 February at 10:30 am at the school hall. Parents are welcome. – {{business}}");
    expect(compose("ptm", KINDS[3][1], "en", "Class 5")).toBe("Hello, the parent-teacher meeting for Class 5 is on 6 February at 10 am, with Ms Rao. Please come. – {{business}}");
  });
  it("the information is the school's own words with the one link, never changed", () => {
    expect(compose("info", KINDS[4][1], "en", "Class 5")).toBe("Hello, Class 5: Bring a colour pencil box Last day: 10 February. https://forms.example.org/q7 – {{business}}");
  });
  it("the fee reminder keeps the amount and the due day as the campaign's own fields (no child's name)", () => {
    expect(compose("fee_due", F({}), "en")).toContain("{{amount}}");
    expect(compose("fee_due", F({}), "en")).toContain("{{due_date}}");
    expect(compose("fee_due", F({}), "te")).not.toMatch(/\{student\}/);
  });
  it("the bubble puts the school's name in; the name made for the campaign is short and plain", () => {
    expect(bubble("Hello – {{business}}", "Vidya Public School")).toBe("Hello – Vidya Public School");
    expect(nameOf("exam", EXAM, "Class 5", "Exam")).toBe("Exam, Term 2, Class 5");
    expect(nameOf("fee_due", F({}), "", "Fee reminder")).toBe("Fee reminder");
  });
  it("12-hour clock", () => {
    expect([clock12("00:05"), clock12("09:00"), clock12("12:30"), clock12("21:45")]).toEqual(["12:05 am", "9 am", "12:30 pm", "9:45 pm"]);
  });
});

describe("when it goes", () => {
  const at = (day: string, h: number, m = 0) => ({ day, minutes: h * 60 + m });
  it("now: in a quarter of an hour; inside the quiet hours it waits for 9:00 (tomorrow when it is evening)", () => {
    expect(plan("exam", EXAM, { mode: "now", day: "", time: "", remind: false }, at("2027-01-02", 10, 0))).toMatchObject({ firstDay: "2027-01-02", firstTime: "10:15", tomorrow: false });
    expect(plan("exam", EXAM, { mode: "now", day: "", time: "", remind: false }, at("2027-01-02", 21, 30))).toMatchObject({ firstDay: "2027-01-03", firstTime: "09:00", tomorrow: true });
    expect(plan("exam", EXAM, { mode: "now", day: "", time: "", remind: false }, at("2027-01-02", 6, 0))).toMatchObject({ firstDay: "2027-01-02", firstTime: "09:00", tomorrow: false });
  });
  it("steps count in days from the anchor day (the exam's first day): sent 3 days before = -3", () => {
    const p = plan("exam", EXAM, { mode: "day", day: "2027-01-02", time: "10:00", remind: false }, at("2026-12-31", 12))!;
    expect(p).toMatchObject({ anchor: "2027-01-05", steps: [{ offset_days: -3, time: "10:00" }] });
  });
  it("a time in the quiet hours moves to 9:00 (an evening one to the next morning)", () => {
    expect(plan("event", F({ title: "x", first: "2027-02-01", time: "10:00" }), { mode: "day", day: "2027-01-30", time: "22:00", remind: false }, at("2026-12-31", 12))).toMatchObject({ firstDay: "2027-01-31", firstTime: "09:00", steps: [{ offset_days: -1, time: "09:00" }] });
    expect(plan("event", F({ title: "x", first: "2027-02-01", time: "10:00" }), { mode: "day", day: "2027-01-30", time: "07:30", remind: false }, at("2026-12-31", 12))).toMatchObject({ firstDay: "2027-01-30", firstTime: "09:00" });
  });
  it("one reminder 9:00 the day before, only when ticked, only for exam / event / meeting / fee, and only if it comes after the first send", () => {
    const f = F({ ...EXAM });
    expect(plan("exam", f, { mode: "day", day: "2027-01-02", time: "10:00", remind: true }, at("2026-12-31", 12))).toMatchObject({ steps: [{ offset_days: -3, time: "10:00" }, { offset_days: -1, time: "09:00" }], reminderDay: "2027-01-04" });
    expect(plan("exam", f, { mode: "day", day: "2027-01-04", time: "10:00", remind: true }, at("2026-12-31", 12))!.reminderDay).toBeNull();
    expect(plan("holiday", F({ title: "x", first: "2027-01-14" }), { mode: "day", day: "2027-01-10", time: "10:00", remind: true }, at("2026-12-31", 12))!.steps).toHaveLength(1);
  });
  it("a fee reminder counts from each parent's OWN due day: on the day at 10:00 (or the chosen time inside the hours), and once more the day before when ticked, in the order they happen", () => {
    expect(plan("fee_due", F({}), { mode: "day", day: "", time: "", remind: false }, at("2026-12-31", 12))!.steps).toEqual([{ offset_days: 0, time: "10:00" }]);
    expect(plan("fee_due", F({}), { mode: "day", day: "", time: "11:30", remind: true }, at("2026-12-31", 12))!.steps).toEqual([{ offset_days: -1, time: "09:00" }, { offset_days: 0, time: "11:30" }]);
    expect(plan("fee_due", F({}), { mode: "day", day: "", time: "22:00", remind: false }, at("2026-12-31", 12))!.steps).toEqual([{ offset_days: 0, time: "10:00" }]);
  });
  it("refuses a day or time that is not one, and a step outside the engine's range (-60 to 180 days)", () => {
    expect(plan("exam", EXAM, { mode: "day", day: "", time: "10:00", remind: false }, at("2026-12-31", 12))).toBeNull();
    expect(plan("exam", F({ ...EXAM, first: "2027-06-01" }), { mode: "day", day: "2026-12-31", time: "10:00", remind: false }, at("2026-12-31", 12))).toBeNull();
  });
  it("addDays crosses month and year ends", () => {
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2027-03-01", -1)).toBe("2027-02-28");
  });
});
