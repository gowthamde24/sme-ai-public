import { describe, expect, it } from "vitest";

import { callerName, mayBookFromCall, parseVisitAsked, saidWords, VISIT_ASKED_REASONS } from "./visit-asked";

/** "Book this visit" (C1, 22 Dec 2026): the call's `visit_asked` as the screens read it. */
describe("parseVisitAsked", () => {
  it("absent (an older API) is undefined: nothing new is drawn", () => {
    expect(parseVisitAsked(undefined)).toBeUndefined();
    expect(parseVisitAsked("yes")).toBeUndefined();
    expect(parseVisitAsked([])).toBeUndefined();
  });
  it("null: the call asked for no visit", () => {
    expect(parseVisitAsked(null)).toBeNull();
  });
  it("a clear time is kept for the preselection; bookable with no reason", () => {
    expect(parseVisitAsked({ at: "2026-12-27T05:30:00Z", day_text: "Saturday", time_text: "11 am", bookable: true, reason: null })).toEqual({ at: "2026-12-27T05:30:00Z", dayText: "Saturday", timeText: "11 am", bookable: true, reason: null });
  });
  it("only words, no time: at is null (never guessed)", () => {
    expect(parseVisitAsked({ at: null, day_text: "  this   weekend ", time_text: null, bookable: true, reason: null })).toEqual({ at: null, dayText: "this weekend", timeText: null, bookable: true, reason: null });
    expect(parseVisitAsked({ at: "Saturday", bookable: true, reason: null })?.at).toBeNull();
  });
  it.each(VISIT_ASKED_REASONS.map((r) => [r]))("reason %s: not bookable, the reason kept", (reason) => {
    expect(parseVisitAsked({ at: null, day_text: null, time_text: null, bookable: false, reason })).toEqual({ at: null, dayText: null, timeText: null, bookable: false, reason });
  });
  it("a reason the web does not know: never a button, no sentence", () => {
    expect(parseVisitAsked({ at: null, bookable: true, reason: "something_new" })).toMatchObject({ bookable: false, reason: null });
  });
  it("bookable must be true exactly", () => {
    expect(parseVisitAsked({ bookable: "true", reason: null })?.bookable).toBe(false);
  });
});

describe("the name and the roles", () => {
  it("prefills with the API's real name, else the captured name, else nothing", () => {
    expect(callerName({ name: "Lakshmi", captured: { name: "Laxmi" } })).toBe("Lakshmi");
    expect(callerName({ name: null, captured: { name: " Ravi " } })).toBe("Ravi");
    expect(callerName({ name: "", captured: {} })).toBeNull();
  });
  it("Owner, Admin and Sales may book; a Viewer or an unknown role may not", () => {
    expect(["owner", "admin", "sales"].every(mayBookFromCall)).toBe(true);
    expect(mayBookFromCall("viewer")).toBe(false);
    expect(mayBookFromCall(undefined)).toBe(false);
  });
  it("the caller's words are joined as said", () => {
    expect(saidWords({ at: null, dayText: "Saturday", timeText: "evening", bookable: true, reason: null })).toBe("Saturday, evening");
    expect(saidWords({ at: null, dayText: null, timeText: null, bookable: true, reason: null })).toBeNull();
  });
});
