import { afterEach, describe, expect, it, vi } from "vitest";

import { fromLog } from "@/lib/everything/model";

import { parseLogItem } from "./activity-log";

const ROW = { key: "support:33333333-3333-4333-8333-333333333333", kind: "support", id: "33333333-3333-4333-8333-333333333333", at: "2026-12-15T12:00:00Z", who: "support", summary: "Stack19 support viewed your account", reason: "your support request" };
afterEach(() => vi.unstubAllEnvs());

describe("\"Stack19 support viewed your account\" in Everything it did (SUPPORT_ACCESS_SCREENS)", () => {
  it("off: the row is skipped, as before; on: it is read with its reason and never names the staff member", () => {
    expect(parseLogItem(ROW)).toBeNull();
    vi.stubEnv("SUPPORT_ACCESS_SCREENS", "1");
    const item = parseLogItem(ROW)!;
    expect(item).toMatchObject({ kind: "support", reason: "your support request" });
    const entry = fromLog(item);
    expect(entry).toMatchObject({ key: "ev.support", vars: { reason: "your support request", brand: "Stack19" }, undo: null, href: null });
  });
});
