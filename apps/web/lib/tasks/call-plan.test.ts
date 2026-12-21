import { describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";
import { parsePlanExtras } from "@/lib/api/plan-extras";

import { BLOCK_REASONS, SKIP_REASONS, callBlock, parseSkippedCounts, parseSkippedSample, skipKey } from "./call-plan";

describe("a plan that calls people (21 Dec 2026, agreed with C1)", () => {
  it("can be approved only when the API says calling is available; an API that says nothing is 'cannot call'", () => {
    expect(callBlock({ calls_available: true }, "call")).toBeNull();
    expect(callBlock({}, "call")).toBe("pc.block.other");
    expect(callBlock({ calls_available: "yes" }, "both")).toBe("pc.block.other");
    expect(callBlock({ calls_available: false, calls_blocked_reason: "no_own_number" }, "both")).toBe("pc.block.no_own_number");
    expect(callBlock({ calls_available: false, calls_blocked_reason: "something_new" }, "call")).toBe("pc.block.other");
  });
  it("a WhatsApp plan, or one with no channel, is never blocked by calling", () => {
    expect(callBlock({ calls_available: false }, "whatsapp")).toBeNull();
    expect(callBlock({}, null)).toBeNull();
  });
  it("a conversation's plan is read by the same rule", () => {
    const x = parsePlanExtras({ channel: "call", calls_available: false, calls_blocked_reason: "billing_blocked", consent: { callable: 1, skipped: 2, reason_counts: { no_phone: 2 } } });
    expect(x).toMatchObject({ blocked: "pc.block.billing_blocked", skipped: [{ word: "pc.skip.no_phone", count: 2 }] });
    expect(parsePlanExtras({ channel: "whatsapp" }).blocked).toBeNull();
  });
  it("who is left out: counts by reason, the largest first; ten names at most, with the reason; nothing unusable", () => {
    expect(parseSkippedCounts({ no_phone: 2, weekly_limit: 4, archived: 0, new_one: 2, new_two: 1, opted_out: "2" })).toEqual([{ word: "pc.skip.weekly_limit", count: 4 }, { word: "pc.skip.other", count: 3 }, { word: "pc.skip.no_phone", count: 2 }]);
    expect(parseSkippedCounts(null)).toEqual([]);
    expect(parseSkippedSample([{ name: "Asha", reason: "no_phone" }, { name: "Ravi" }, "Lakshmi", { name: " " }, 3])).toEqual([{ name: "Asha", word: "pc.skip.no_phone" }, { name: "Ravi", word: null }, { name: "Lakshmi", word: null }]);
    expect(parseSkippedSample(Array.from({ length: 12 }, () => "x"))).toHaveLength(10);
  });
  it("every reason has its own words in the four languages; an unknown one reads 'other reasons'", () => {
    const keys = [...SKIP_REASONS.map((r) => `pc.skip.${r}`), ...BLOCK_REASONS.map((r) => `pc.block.${r}`), "pc.skip.other", "pc.block.other", "pc.skip.names", "tk.err.calls_off", "jobs.err.test_not_available"];
    const en = appDict("en") as Record<string, string>;
    for (const lang of ["en", "te", "hi", "kn"] as const) for (const k of keys) {
      const word = (appDict(lang) as Record<string, string>)[k];
      expect(word, `${lang} ${k}`).toBeTruthy();
      if (lang !== "en") expect(word, `${lang} ${k}`).not.toBe(en[k]);
    }
    expect(skipKey("brand_new")).toBe("pc.skip.other");
  });
});
