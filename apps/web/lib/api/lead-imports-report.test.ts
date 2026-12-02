import { describe, expect, it } from "vitest";

import { parseSheetLink, parseSyncReport } from "./lead-imports";

const LINK = { id: "11111111-1111-4111-8111-111111111112", status: "active", source: "google_sheet", last_synced_at: "2026-12-02T11:59:00Z", last_row_count: 7, last_result: null, last_error: null, created_at: "2026-12-02T10:00:00Z", next_sync_at: "2026-12-02T12:04:00Z" };

describe("the sheet link with C1's sync_every_min and report (2 Dec 2026)", () => {
  it("reads sync_every_min and the report; an older answer without them still reads", () => {
    const l = parseSheetLink({ ...LINK, sync_every_min: 5, report: { rows_read: 7, added: 3, merged: 1, already_imported: 1, other_not_added: 0, skipped_total: 2, skipped: [{ row: 7, reason: "no_phone" }, { row: 9, reason: "phone_unreadable", kept_by_email: true }] } });
    expect(l.sync_every_min).toBe(5);
    expect(l.report).toMatchObject({ added: 3, merged: 1, already_imported: 1, skipped_total: 2 });
    expect(l.report!.skipped).toEqual([{ row: 7, reason: "no_phone", kept_by_email: false }, { row: 9, reason: "phone_unreadable", kept_by_email: true }]);
    const old = parseSheetLink(LINK);
    expect(old.sync_every_min).toBeNull();
    expect(old.report).toBeNull();
  });
  it("a number of minutes that makes no sense is no number (the screen says 'every few minutes')", () => {
    for (const bad of [0, -1, 1.5, 5000, "5", null]) expect(parseSheetLink({ ...LINK, sync_every_min: bad }).sync_every_min).toBeNull();
  });
  it("a report that is not the shape is no report; it never fails the page", () => {
    for (const bad of [null, "x", [], 5]) expect(parseSyncReport(bad)).toBeNull();
    expect(() => parseSheetLink({ ...LINK, report: "broken" })).not.toThrow();
    expect(parseSheetLink({ ...LINK, report: "broken" }).report).toBeNull();
  });
  it("only a skipped row with a known reason and a real row number is kept (at most 50); a stranger's reason or a cell's text is dropped", () => {
    const skipped = [{ row: 3, reason: "no_phone" }, { row: 0, reason: "no_phone" }, { row: 4, reason: "secret_reason" }, { row: 5, reason: "duplicate_in_file", text: "Ravi 90000" }, ...Array.from({ length: 60 }, (_, i) => ({ row: 10 + i, reason: "no_phone" }))];
    const r = parseSyncReport({ rows_read: 90, added: 0, merged: 0, already_imported: 0, other_not_added: 0, skipped_total: 63, skipped })!;
    expect(r.skipped).toHaveLength(50);
    expect(r.skipped.slice(0, 2)).toEqual([{ row: 3, reason: "no_phone", kept_by_email: false }, { row: 5, reason: "duplicate_in_file", kept_by_email: false }]);
    expect(JSON.stringify(r)).not.toContain("Ravi");
    expect(r.skipped_total).toBe(63);
  });
  it("counts that are not whole numbers read as 0", () => {
    const r = parseSyncReport({ rows_read: -1, added: 1.5, merged: "2", already_imported: null, other_not_added: 3, skipped_total: 0, skipped: [] })!;
    expect([r.rows_read, r.added, r.merged, r.already_imported, r.other_not_added]).toEqual([0, 0, 0, 0, 3]);
  });
});
