import { describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";
import { parseTask } from "@/lib/api/tasks";
import { PAUSE_REASONS } from "@/lib/outreach/types";

describe("a pause by our support (C1's PR-6, the word 'staff')", () => {
  it("the shop's readers take the word, so its pages never fail on it", () => {
    expect(PAUSE_REASONS).toContain("staff");
    expect(() => parseTask({ pause_reason: "staff" })).not.toThrow(/pause_reason/);
  });
  it("every language says our support paused it", () => {
    for (const lang of ["en", "te", "hi", "kn"] as const) {
      const d = appDict(lang) as Record<string, string>;
      expect(d["ol.paused.staff"], lang).toBeTruthy();
      expect(d["tk.live.paused.staff"], lang).toBeTruthy();
      expect(d["ol.paused.staff"], lang).not.toBe(d["ol.paused.owner"]);
    }
  });
});
