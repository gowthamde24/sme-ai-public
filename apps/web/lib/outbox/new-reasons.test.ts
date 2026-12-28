import { describe, expect, it } from "vitest";

import { isHeld } from "@/components/v2/app/chats/v6/queue/queue-model";
import app from "@/i18n/strings/app.json";
import { OUTBOX_REASONS } from "@/lib/api/outbox";

import { mayOnePress } from "./one-press";

/** The seven reasons an automatic price reply can wait for (C1 #1854): the web must know them BEFORE the worker that writes them runs. */
const NEW = ["gst_not_said", "gst_unclear", "two_prices", "name_silenced", "wholesale", "other_unit", "changed"] as const;
const words = app as unknown as Record<string, Record<string, string>>;

describe("the new waiting reasons", () => {
  it("are known words, with a sentence in all four languages", () => {
    for (const r of NEW) {
      expect(OUTBOX_REASONS as readonly string[]).toContain(r);
      for (const lang of ["en", "te", "hi", "kn"]) expect(words[`outbox.reason.${r}`]?.[lang], `${r} ${lang}`).toBeTruthy();
    }
  });
  it("hold a message for a person: never one press, never sent by itself", () => {
    for (const r of NEW) {
      expect(mayOnePress({ status: "needs_approval", reason: r, flags: [], source: "assistant", model_flagged: false, uncertain: false, edited_at: null })).toBe(false);
      expect(mayOnePress({ status: "needs_approval", reason: r, flags: [], source: "owner", model_flagged: false, uncertain: false, edited_at: null })).toBe(false);
    }
  });
  it("count as waiting for an OK in the chat queue", () => {
    for (const r of NEW) expect(isHeld({ status: "failed", failureCode: r } as never)).toBe(true);
  });
  it("an unknown reason of a newer API says 'This waits for you', in every language, and breaks nothing", () => {
    expect(words["outbox.reason.other"].en).toBe("This waits for you");
    for (const lang of ["te", "hi", "kn"]) expect(words["outbox.reason.other"][lang]).toBeTruthy();
    expect(mayOnePress({ status: "needs_approval", reason: "other", flags: [], source: "owner", model_flagged: false, uncertain: false, edited_at: null })).toBe(false);
  });
});
