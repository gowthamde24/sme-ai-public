import { describe, expect, it } from "vitest";

import { daysAgo, looksLikePhone, problemsOf, readDate, readPasted } from "./types";

const TODAY = "2026-12-21";
const ok = { name: "Meena", phone: "98480 22338", visitedOn: "2026-12-20", askedAbout: "bridal silk saree" };

describe("the visit list: dates, day first as people in India write them", () => {
  it.each([["21/12/2026", "2026-12-21"], ["3-4-26", "2026-04-03"], ["20.12", "2026-12-20"], ["20 Dec", "2026-12-20"], ["1st december 2026", "2026-12-01"], ["2026-12-18", "2026-12-18"]])("%s is %s", (text, day) => expect(readDate(text, TODAY)).toBe(day));
  it("no year: the nearest such day, also over New Year", () => {
    expect(readDate("30/12", "2027-01-02")).toBe("2026-12-30");
    expect(readDate("2/1", "2026-12-30")).toBe("2027-01-02");
  });
  it.each(["", "yesterday", "31/02/2026", "12/21/2026", "bridal", "20"])("'%s' is no date: never a guess", (text) => expect(readDate(text, TODAY)).toBeNull());
  it("the visit day is day 0; 7 days back is still allowed, 8 is too old, tomorrow is in the future", () => {
    expect(daysAgo("2026-12-14", TODAY)).toBe(7);
    expect(problemsOf({ ...ok, visitedOn: "2026-12-14" }, TODAY, 7)).toEqual([]);
    expect(problemsOf({ ...ok, visitedOn: "2026-12-13" }, TODAY, 7)).toEqual(["old"]);
    expect(problemsOf({ ...ok, visitedOn: "2026-12-22" }, TODAY, 7)).toEqual(["future"]);
    expect(problemsOf({ ...ok, visitedOn: TODAY }, TODAY, 7)).toEqual([]);
  });
  it("every part is needed for every person", () => expect(problemsOf({ name: " ", phone: "123", visitedOn: "", askedAbout: "x" }, TODAY, 7)).toEqual(["name", "phone", "date", "asked"]));
});

describe("the visit list: phones and a pasted list", () => {
  it("ten digits, with or without 0 or 91", () => {
    for (const p of ["9848022338", "+91 98480 22338", "098480-22338"]) expect(looksLikePhone(p), p).toBe(true);
    for (const p of ["12345", "1848022338", "21/12/2026", "abc"]) expect(looksLikePhone(p), p).toBe(false);
  });
  it("rows copied from Excel (tabs) with a heading, commas in any order, and a part that is missing stays empty", () => {
    const { people, tooMany } = readPasted("Name\tPhone\tDate\tAsked about\nMeena\t9848022338\t20/12/2026\tbridal silk saree\n9848022339, Ravi, 19 Dec, cotton saree, blue\nAsha, 9848022330, kanchi pattu", TODAY, 200);
    expect(tooMany).toBe(false);
    expect(people).toEqual([
      { name: "Meena", phone: "9848022338", visitedOn: "2026-12-20", askedAbout: "bridal silk saree" },
      { name: "Ravi", phone: "9848022339", visitedOn: "2026-12-19", askedAbout: "cotton saree, blue" },
      { name: "Asha", phone: "9848022330", visitedOn: "", askedAbout: "kanchi pattu" },
    ]);
  });
  it("never more people than one list may have", () => {
    const got = readPasted(Array.from({ length: 5 }, (_, i) => `P${i}, 984802233${i}, 20/12, x y`).join("\n"), TODAY, 3);
    expect(got.people).toHaveLength(3);
    expect(got.tooMany).toBe(true);
  });
});
