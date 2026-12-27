import { describe, expect, it } from "vitest";

import { weightOf, type NeedsCard } from "./types";
import { callerNameOf, groupVisits, repeatsIn, visitsWaiting } from "./visit-group";

type P = Extract<NeedsCard, { type: "person" }>;
const AT = "2026-12-28T05:30:00Z";
const asked = { at: AT, dayText: null, timeText: null, bookable: true, reason: null };
const ask = (id: string, over: Partial<P> = {}): P => ({ type: "person", key: `visit_requested-${id}`, at: `2026-12-27T0${id}:00:00Z`, id, customer: "A caller", city: null, leadHref: null, gist: null, visitAt: AT, bookHref: "/v", book: { asked, name: null, base: "/b" }, callBack: { phone: "+910000000001", onDoNotCall: false, expiresAt: AT }, ...over }) as P;

describe("one row for the same person and the same visit time (owner, 27 Dec 2026)", () => {
  it("five calls are one row that stands for five, with the name any of them knows", () => {
    const out = groupVisits([ask("5"), ask("4"), ask("3", { customer: "Meena R" }), ask("2"), ask("1")]);
    expect(out).toHaveLength(1);
    expect(out[0]).toMatchObject({ id: "5", customer: "Meena R", also: ["4", "3", "2", "1"] });
    expect(weightOf(out[0])).toBe(1); // one thing to handle, however often they asked
    expect(repeatsIn(out)).toBe(4);
    expect(visitsWaiting(out)).toBe(1);
  });
  it("another time, another number, a test call, or only the same name: rows of their own", () => {
    const other = { phone: "+910000000002", onDoNotCall: false, expiresAt: AT };
    const out = groupVisits([ask("5", { customer: "Ravi" }), ask("4", { customer: "Ravi", visitAt: "2026-12-28T06:30:00Z" }), ask("3", { customer: "Ravi", callBack: other }), ask("2", { customer: "Ravi", test: true }), ask("1", { customer: "Ravi", callBack: null })]);
    expect(out).toHaveLength(5);
    expect(out.every((c) => c.type === "person" && c.also === undefined)).toBe(true);
  });
  it("the same customer without a kept number is the same person; the call that can be booked is the row's; everything else keeps its place", () => {
    const person = ask("9", { bookHref: null, visitAt: null });
    const no = { asked: { ...asked, bookable: false, reason: "no_number" as never }, name: null, base: "/b" };
    const out = groupVisits([ask("5", { leadHref: "/l/1", callBack: null, book: no }), person, ask("3", { leadHref: "/l/1" })]);
    expect(out.map((c) => (c as P).id)).toEqual(["3", "9"]);
    expect((out[0] as P).also).toEqual(["5"]);
  });
  it("a name: the saved one first, else the one said on the call; placeholders are none", () => {
    expect(callerNameOf("Asha", "Ravi")).toBe("Asha");
    expect(callerNameOf("A caller", "Ravi")).toBe("Ravi");
    expect(callerNameOf("Customer ending 210", "Ravi")).toBe("Ravi");
    expect(callerNameOf("Customer ending 210", null)).toBe("Customer ending 210");
    expect(callerNameOf(null, null)).toBeNull();
  });
});
