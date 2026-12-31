import { describe, expect, it } from "vitest";

import { KINDS } from "@/lib/api/campaigns";

import { kindsFor } from "./campaign-logic";
import { kindFromAddress, messageTiles } from "./messages-model";

const BASE = "/app/tenants/t1";
const SCHOOL = ["programmes", "fees", "dues", "campaigns"];

describe("the first step of Messages to parents", () => {
  it("a school with fees has every kind, the marks screen last, in this order", () => {
    expect(messageTiles(BASE, SCHOOL, { marks: true }).map((t) => t.kind)).toEqual(["fee_due", "exam", "event", "holiday", "ptm", "info", "marks"]);
  });
  it("each tile opens the form of its kind (or the marks screen)", () => {
    const by = Object.fromEntries(messageTiles(BASE, SCHOOL, { marks: true }).map((t) => [t.kind, t.href]));
    expect(by.fee_due).toBe(`${BASE}/announcements/new?kind=fee_due`); // (every tile stays under the Messages to parents row)
    expect(by.exam).toBe(`${BASE}/announcements/new?kind=exam`);
    expect(by.info).toBe(`${BASE}/announcements/new?kind=info`);
    expect(by.marks).toBe(`${BASE}/marks`);
  });
  it("marks only where the person and the flag allow; no fee reminder without the fees module; nothing without the school module", () => {
    expect(messageTiles(BASE, SCHOOL, { marks: false }).map((t) => t.kind)).not.toContain("marks");
    expect(messageTiles(BASE, ["programmes"], { marks: true }).map((t) => t.kind)).not.toContain("fee_due");
    expect(messageTiles(BASE, ["fees", "dues"], { marks: true }).map((t) => t.kind)).toEqual(["fee_due"]);
    expect(messageTiles(BASE, ["quotes", "orders"], { marks: true })).toEqual([]);
  });
  it("the form offers the parent meeting and the information only while the school messages are on", () => {
    expect(KINDS).toEqual(expect.arrayContaining(["ptm", "info"]));
    expect(kindsFor(SCHOOL)).not.toContain("ptm");
    expect(kindsFor(SCHOOL)).not.toContain("info");
    expect(kindsFor(SCHOOL, true)).toEqual(expect.arrayContaining(["ptm", "info", "exam", "fee_due"]));
    expect(kindsFor(["quotes", "orders"], true)).not.toContain("ptm");
  });
  it("a kind from the address is taken only when the form offers it", () => {
    expect(kindFromAddress("exam", ["exam", "event"])).toBe("exam");
    expect(kindFromAddress("offer", ["exam", "event"])).toBeNull();
    expect(kindFromAddress(["exam"], ["exam"])).toBeNull();
    expect(kindFromAddress(undefined, ["exam"])).toBeNull();
  });
});
