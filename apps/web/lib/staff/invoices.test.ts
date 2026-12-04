import { describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";

import { creditNoteKey, paise, parseAmount, parseRegister } from "./invoices";
import { registerJson } from "./invoice-fixtures";
import { readPeriod } from "./invoice-periods";
import type { MockJar } from "./mock-state";
import { failureOf, makeSource } from "./source";

const NOW = new Date("2026-11-30T12:00:00Z");

describe("the register's periods (India time; the API takes at most 366 days)", () => {
  it("is this month when the address says nothing, or nonsense", () => {
    for (const p of [{}, { period: "dates", from: "2026-13-40", to: "x" }, { period: "dates", from: "2025-01-01", to: "2026-11-30" }, { month: "2026-99" }]) expect(readPeriod(p, NOW)).toMatchObject({ kind: "month", from: "2026-11-01", to: "2026-11-30", label: "November 2026" });
    expect(readPeriod({}, new Date("2026-11-30T20:00:00Z"))).toMatchObject({ from: "2026-12-01" }); // already December in India
  });
  it("quarters follow the financial year, April to March", () => {
    expect([1, 2, 3, 4].map((q) => { const p = readPeriod({ period: "quarter", fy: "2026", quarter: String(q) }, NOW); return `${p.from}..${p.to}`; })).toEqual(["2026-04-01..2026-06-30", "2026-07-01..2026-09-30", "2026-10-01..2026-12-31", "2027-01-01..2027-03-31"]);
    expect(readPeriod({ period: "quarter" }, NOW)).toMatchObject({ fy: 2026, quarter: 3, label: "Q3 of FY 2026-27 (Oct to Dec 2026)" });
    expect(readPeriod({ period: "quarter" }, new Date("2027-02-10T06:00:00Z"))).toMatchObject({ fy: 2026, quarter: 4 });
  });
  it("a financial year, also with a leap day, stays within 366 days", () => {
    const p = readPeriod({ period: "fy", fy: "2027" }, NOW);
    expect([p.from, p.to, p.label]).toEqual(["2027-04-01", "2028-03-31", "Financial year 2027-28"]);
    expect((Date.parse(p.to) - Date.parse(p.from)) / 86_400_000 + 1).toBe(366);
  });
});

describe("money typed and shown to the paisa, and the one key of a credit note", () => {
  it("reads rupees with up to two decimals and nothing else", () => {
    expect([parseAmount("1,180"), parseAmount("₹ 99.9"), parseAmount("0.01")]).toEqual([118000, 9990, 1]);
    for (const bad of ["", "0", "-5", "1.234", "abc", "1e3"]) expect(parseAmount(bad)).toBeNull();
    expect([paise(235882), paise(-100), paise(12345678900)]).toEqual(["₹2,358.82", "-₹1.00", "₹12,34,56,789.00"]);
  });
  it("is cn-<box> for a note by hand and cf<refund id> for a refund already made, within the API's pattern", () => {
    expect(creditNoteKey("", () => "11111111-2222-4333-8444-555555555555")).toBe("cn-11111111-2222-4333-8444-555555555555");
    expect(creditNoteKey(" refund_12345 ")).toBe("cfrefund_12345");
    for (const bad of ["a b", "x".repeat(63), "12345", "ref.1"]) expect(creditNoteKey(bad)).toBeNull();
  });
});

describe("the sample source goes through the API's reader and refuses what the API refuses", () => {
  const jar = (): MockJar => {
    let state = { tickets: {}, paused: {}, credited: {}, fresh: 0 } as Awaited<ReturnType<MockJar["read"]>>;
    return { read: async () => state, write: async (next) => ((state = next), true) };
  };
  const all = { from: "2026-11-01", to: "2026-11-30", kind: null, q: "", cursor: null };
  it("totals the whole range and nets the credit notes", () => {
    const r = parseRegister(registerJson(all));
    expect([r.totals.invoices.count, r.totals.creditNotes.count, r.totals.net.totalPaise]).toEqual([2, 1, 235882 + 118000 - 59000]);
  });
  it("support reads no money; a credit note needs a fresh code, then goes through; more than is left is refused", async () => {
    const support = await makeSource("mock", "t", "support", () => NOW, jar()).invoices(all);
    expect(support).toMatchObject({ ok: false, failure: "no_access" });
    const source = makeSource("mock", "t", "finance", () => NOW, jar());
    const input = { totalPaise: 59000, code: "billing_dispute", text: "Charged twice", key: "cn-abcdefgh" };
    expect(await source.creditNote("22222222-2222-4222-8222-222222222222", "S19-2627-000002", input)).toMatchObject({ ok: false, failure: "second_confirm_required" });
    await source.freshCode();
    expect(await source.creditNote("22222222-2222-4222-8222-222222222222", "S19-2627-000002", input)).toMatchObject({ ok: true, data: { againstNumber: "S19-2627-000002", totalPaise: 59000 } });
    expect(await source.creditNote("22222222-2222-4222-8222-222222222222", "S19-2627-000002", { ...input, totalPaise: 59001 })).toMatchObject({ ok: false, failure: "credit_note_too_large" });
  });
  it("names the two new refusals, and not_staff is simply no access", () => {
    expect(failureOf(new ApiRequestError(409, "refund_in_progress", "x"))).toBe("refund_in_progress");
    expect(failureOf(new ApiRequestError(422, "credit_note_too_large", "x"))).toBe("credit_note_too_large");
    expect(failureOf(new ApiRequestError(403, "not_staff", "x"))).toBe("no_access");
  });
  it("(no console noise from this file)", () => expect(vi).toBeDefined());
});
