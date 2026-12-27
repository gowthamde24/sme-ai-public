import { describe, expect, it } from "vitest";

import { LANGS } from "@/i18n/lang";

import { notSentWords } from "./not-sent-words";

/** Every reason the outbox can stop a message with (the check of outbox_messages.reason, the ones a blocked message keeps). */
const BLOCKED = ["no_inbound_window", "auto_off", "switch_off", "no_contact", "no_phone", "stopped", "erased", "no_opt_in", "no_key", "daily_limit", "auto_limit", "owner_rejected", "send_failed", "not_confirmed"];

describe("why a message did not go", () => {
  it("has a sentence for every reason of a stopped message, in every language, and no 'what to do next'", () => {
    for (const lang of LANGS) {
      const words = notSentWords(lang);
      for (const reason of BLOCKED) expect(words[`chats6.ns.${reason}`], `${lang} ${reason}`).toBeTruthy();
      expect(Object.keys(words).filter((k) => k.endsWith(".next") || !k.startsWith("chats6.ns."))).toEqual([]);
    }
    expect(notSentWords("en")["chats6.ns.not_confirmed"]).toBe("Answer first: is this a customer?");
  });
});
