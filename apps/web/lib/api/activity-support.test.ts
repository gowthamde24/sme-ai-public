import { afterEach, describe, expect, it, vi } from "vitest";

import { fromLog } from "@/lib/everything/model";

import { appDict } from "@/i18n/app";

import { SUPPORT_ACTIONS, parseLogItem } from "./activity-log";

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

  it("since #1572 the row says WHAT staff did: each closed word has its own words; an unknown word is 'made a change'; no word (an older API) keeps the words of before", () => {
    vi.stubEnv("SUPPORT_ACCESS_SCREENS", "1");
    const keyOf = (action?: unknown) => fromLog(parseLogItem(action === undefined ? ROW : { ...ROW, action })!).key;
    expect(keyOf()).toBe("ev.support");
    expect(keyOf("view")).toBe("ev.support");
    expect(keyOf("number_renewal")).toBe("ev.support.number_renewal");
    expect(keyOf("dnc_add")).toBe("ev.support.dnc_add");
    // the staff console P1 words (C1's PR-6..PR-12)
    for (const w of ["staff_pause", "call_hangup", "key_revoke", "calendar_revoke", "sessions_end", "plan_cancel", "deletion_cancel", "member_remove", "owner_change", "profile_fix", "stock_told", "number_release", "pack_fix"]) expect(keyOf(w), w).toBe(`ev.support.${w}`);
    expect(keyOf("picker_set")).toBe("ev.support.change");
    expect(keyOf(42)).toBe("ev.support");
    expect(parseLogItem({ ...ROW, kind: "action", action: "pause" })).not.toHaveProperty("action");
  });
  it("every action has its line in all four languages, with the brand and the reason in it", () => {
    for (const lang of ["en", "te", "hi", "kn"] as const) {
      const d = appDict(lang) as Record<string, string>;
      for (const a of SUPPORT_ACTIONS) {
        const line = d[a === "view" ? "ev.support" : `ev.support.${a}`];
        expect(line, `${lang} ${a}`).toMatch(/\{brand\}.*\{reason\}|\{reason\}/);
        expect(line, `${lang} ${a}`).toContain("{brand}");
      }
    }
  });
});
