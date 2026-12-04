import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ list: vi.fn() }));
vi.mock("@/lib/api/activity-log", () => ({ listActivityLog: (...a: unknown[]) => h.list(...a) }));
vi.mock("@/lib/assistant-work/source", () => ({ readActivity: vi.fn(async () => null) }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { isCursor, readEverything, readOlder } from "./source";

const CTX = { token: "tok", tenantId: "66666666-6666-4666-8666-666666666666" };
const item = (kind: "call" | "message" | "action", n: number, at: string) => ({ key: `${kind}:${n}`, kind, id: `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`, at, waiting: false, undo: "none", who: "assistant", summary: `s${n}`, status: kind === "message" ? "sent" : "done", direction: "outbound", contactName: `C${n}`, leadId: null, sandbox: false, refused: false });
beforeEach(() => {
  h.list.mockReset();
});

describe("Everything it did: older entries (C1's activity-log cursors)", () => {
  it("the first read keeps each kind's next_cursor; a kind with none has nothing older", async () => {
    h.list.mockImplementation(async (_t: string, _id: string, o: { kind: string }) => ({ items: [item(o.kind as never, 1, new Date().toISOString())], nextCursor: o.kind === "call" ? "cur-call" : o.kind === "message" ? "cur-msg" : null }));
    const r = await readEverything(CTX, "on");
    expect(r.cursors).toEqual({ calls: "cur-call", messages: "cur-msg" });
    expect(r.entries).toHaveLength(3);
  });
  it("Show older asks each kind for its own next page with its own cursor, merges them newest first, and returns the new cursors", async () => {
    h.list.mockImplementation(async (_t: string, _id: string, o: { kind: string; cursor: string }) =>
      o.kind === "call" ? { items: [item("call", 10, "2026-11-20T10:00:00Z"), item("call", 11, "2026-11-18T10:00:00Z")], nextCursor: "c2" } : { items: [item("message", 20, "2026-11-19T10:00:00Z")], nextCursor: null });
    const r = await readOlder(CTX, { calls: "c1", messages: "m1" });
    expect(h.list).toHaveBeenCalledWith("tok", CTX.tenantId, { kind: "call", limit: 50, cursor: "c1" });
    expect(h.list).toHaveBeenCalledWith("tok", CTX.tenantId, { kind: "message", limit: 50, cursor: "m1" });
    expect(r.entries.map((e) => e.id)).toEqual(["c:00000000-0000-4000-8000-000000000010", "m:00000000-0000-4000-8000-000000000020", "c:00000000-0000-4000-8000-000000000011"]);
    expect(r.cursors).toEqual({ calls: "c2" }); // messages has nothing older
    expect(r.missing).toEqual([]);
  });
  it("it goes past the first week on purpose (a person who asks for older wants them)", async () => {
    h.list.mockResolvedValue({ items: [item("call", 1, "2026-01-01T10:00:00Z")], nextCursor: null });
    expect((await readOlder(CTX, { calls: "c1" })).entries).toHaveLength(1);
  });
  it("a kind that cannot be read is named and KEEPS its cursor (a retry asks for the same page); the others still show", async () => {
    h.list.mockImplementation(async (_t: string, _id: string, o: { kind: string }) => {
      if (o.kind === "call") throw new ApiRequestError(500, "boom", "x");
      return { items: [item("message", 1, "2026-11-19T10:00:00Z")], nextCursor: "m2" };
    });
    const r = await readOlder(CTX, { calls: "c1", messages: "m1" });
    expect(r.missing).toEqual(["calls"]);
    expect(r.cursors).toEqual({ calls: "c1", messages: "m2" });
    expect(r.entries).toHaveLength(1);
  });
  it("a cursor the API no longer accepts (422 invalid_cursor) ends that kind quietly", async () => {
    h.list.mockRejectedValue(new ApiRequestError(422, "invalid_cursor", "x"));
    const r = await readOlder(CTX, { calls: "stale" });
    expect(r).toEqual({ entries: [], cursors: {}, missing: [] });
  });
  it("a rejected session is thrown; a cursor that is not a short plain string is never sent", async () => {
    h.list.mockRejectedValue(new ApiAuthError("x"));
    await expect(readOlder(CTX, { calls: "c1" })).rejects.toBeInstanceOf(ApiAuthError);
    h.list.mockReset();
    await readOlder(CTX, { calls: "a;b", messages: "a b", changes: "x".repeat(301) } as never); // (an opaque cursor may hold / + = . : but never a space, a semicolon or more than 300 characters; it only ever travels as an encoded query value)
    expect(h.list).not.toHaveBeenCalled();
    for (const ok of ["abc", "A1_-=.:+/", "x".repeat(300)]) expect(isCursor(ok)).toBe(true);
    for (const bad of ["", " ", "a b", "x".repeat(301), 5, null, "a;b"]) expect(isCursor(bad)).toBe(false);
  });
});
