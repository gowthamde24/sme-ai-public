import { describe, expect, it } from "vitest";

import app from "@/i18n/strings/app.json";
import { OUTBOX_REASONS } from "@/lib/api/outbox";

import { mayOnePress } from "./one-press";

const words = app as unknown as Record<string, Record<string, string>>;
const LANGS = ["en", "te", "hi", "kn"] as const;

describe("a test business sends nothing (demo) and a customer who may want no more messages (maybe_stop), 31 Dec 2026", () => {
  it("are known reasons, with a sentence for a held message and one for a blocked message in all four languages", () => {
    for (const r of ["demo", "maybe_stop"] as const) {
      expect(OUTBOX_REASONS as readonly string[]).toContain(r);
      for (const lang of LANGS) {
        expect(words[`outbox.reason.${r}`]?.[lang], `reason ${r} ${lang}`).toBeTruthy();
        expect(words[`outbox.blocked.${r}`]?.[lang], `blocked ${r} ${lang}`).toBeTruthy();
      }
    }
    expect(words["outbox.blocked.demo"].en).toBe("Not sent: this is a test business.");
    expect(words["outbox.reason.maybe_stop"].en).toBe("The customer may want no more messages");
  });
  it("never go with one press", () => {
    for (const reason of ["demo", "maybe_stop"] as const) expect(mayOnePress({ status: "needs_approval", reason, flags: [], source: "owner", model_flagged: false, uncertain: false, edited_at: null })).toBe(false);
  });
});
