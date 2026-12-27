import { describe, expect, it } from "vitest";

import type { NeedsCard } from "../types";
import { nextVisits, type BookedVisit } from "./next-visits";

const NOW = Date.parse("2026-12-27T06:00:00Z"); // 11:30 am in India
const v = (id: string, starts_at: string, over: Partial<BookedVisit> = {}): BookedVisit => ({ id, starts_at, who: id, line: null, status: "booked", ...over });
const ask = (id: string, visitAt: string, over = {}) => ({ type: "person", key: id, id, at: "2026-12-27T01:00:00Z", customer: null, city: null, leadHref: null, gist: null, visitAt, bookHref: "/v", book: { asked: { bookable: true, reason: null }, name: null, base: "" }, ...over }) as unknown as NeedsCard;
const run = (b: BookedVisit[], n: NeedsCard[] = []) => nextVisits(b, n, NOW, "en", (x) => x ?? "a customer");

describe("Next visits", () => {
  it("booked and asked for, soonest first, within seven days; over, cancelled and later ones are not there", () => {
    const { rows, more } = run([v("late", "2027-01-03T05:00:00Z"), v("sat", "2027-01-02T05:00:00Z"), v("over", "2026-12-27T04:00:00Z"), v("gone", "2026-12-29T05:00:00Z", { status: "cancelled" })], [ask("asked", "2026-12-28T05:30:00Z")]);
    expect(rows.map((r) => [r.id, r.state, r.time])).toEqual([["asked", "asked", "11 am"], ["sat", "booked", "10:30 am"]]);
    expect(more).toBe(0);
  });
  it("a request that is already booked, or from a test call, is not told twice; six rows at most", () => {
    expect(run([], [ask("x", "2026-12-28T05:30:00Z", { book: { asked: { bookable: false, reason: "already_booked" } } }), ask("t", "2026-12-28T05:30:00Z", { test: true })]).rows).toEqual([]);
    const many = run(Array.from({ length: 8 }, (_, i) => v(`v${i}`, `2026-12-28T0${i}:00:00Z`)));
    expect([many.rows.length, many.more]).toEqual([6, 2]);
  });
});
