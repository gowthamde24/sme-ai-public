import { describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";
import { parsePlanExtras } from "@/lib/api/plan-extras";

import { BLOCK_REASONS, SKIP_REASONS, blockedKeyOf, parseCallGate, parseSkippedCounts, parseSkippedSample, skipKey } from "./call-plan";

describe("a plan that calls people (21 Dec 2026, agreed with C1)", () => {
  it("can be approved only when the API says calling is available; an API that says nothing is 'cannot call'", () => {
    expect(blockedKeyOf(parseCallGate({ calls_available: true }, "call"))).toBeNull();
    expect(blockedKeyOf(parseCallGate({}, "call"))).toBe("pc.block.other");
    expect(blockedKeyOf(parseCallGate({ calls_available: "yes" }, "both"))).toBe("pc.block.other");
    expect(blockedKeyOf(parseCallGate({ calls_available: false, calls_blocked_reason: "no_own_number" }, "both"))).toBe("pc.block.no_own_number");
    expect(blockedKeyOf(parseCallGate({ calls_available: false, calls_blocked_reason: "something_new" }, "call"))).toBe("pc.block.other");
  });
  it("a WhatsApp plan, or one with no channel, is never blocked by calling", () => {
    expect(blockedKeyOf(parseCallGate({ calls_available: false }, "whatsapp"))).toBeNull();
    expect(blockedKeyOf(parseCallGate({}, null))).toBeNull();
  });
  it("a conversation's plan is read by the same rule", () => {
    expect(parsePlanExtras({ channel: "call", calls_available: false, calls_blocked_reason: "billing_blocked" }).calls).toEqual({ available: false, reason: "billing_blocked" });
    expect(parsePlanExtras({ channel: "whatsapp" }).calls).toBeNull();
  });
  it("who is left out: counts by reason, the largest first; ten names at most, with the reason; nothing unusable", () => {
    expect(parseSkippedCounts({ no_phone: 1, weekly_limit: 4, archived: 0, "Bad key": 3, opted_out: "2" })).toEqual([{ reason: "weekly_limit", count: 4 }, { reason: "no_phone", count: 1 }]);
    expect(parseSkippedCounts(null)).toEqual([]);
    expect(parseSkippedSample([{ name: "Asha", reason: "no_phone" }, { name: "Ravi" }, "Lakshmi", { name: " " }, 3])).toEqual([{ name: "Asha", reason: "no_phone" }, { name: "Ravi", reason: null }, { name: "Lakshmi", reason: null }]);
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
    expect(skipKey(null)).toBe("pc.skip.other");
  });
});
