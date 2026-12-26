import { describe, expect, it } from "vitest";

import { wordsFor } from "@/i18n/app-words";

import { makeT } from "../../words";
import { replyWords } from "./reply-words";

const W = wordsFor("en", ["chats6.", "wa.", "outbox.reason.", "outbox.failure."]);
const t = makeT(W);
const NOW = Date.parse("2026-12-23T17:00:00Z"); // 22:30 in India

describe("what Send came to, in one sentence (review of #1716)", () => {
  it("queued for the morning says the time (planner: quiet hours queue it)", () => {
    expect(replyWords({ status: "queued", reason: "owner_approved", scheduledFor: "2026-12-24T03:30:00Z" }, t, W, NOW)).toBe("Queued. It goes out at 9 am.");
    expect(replyWords({ status: "queued", reason: "owner_approved", scheduledFor: "2026-12-23T17:00:20Z" }, t, W, NOW)).toBe("Queued. It will go soon.");
  });
  it("recheck N4: held for the morning but the customer's 24 hours end first: says it may not go", () => {
    expect(replyWords({ status: "queued", reason: "owner_approved", scheduledFor: "2026-12-24T03:30:00Z" }, t, W, NOW, "2026-12-24T01:00:00Z")).toBe("Queued for 9 am, but the customer's 24 hours end at 6:30 am, so it may not go. You can call instead.");
    expect(replyWords({ status: "queued", reason: "owner_approved", scheduledFor: "2026-12-24T03:30:00Z" }, t, W, NOW, "2026-12-24T05:00:00Z")).toBe("Queued. It goes out at 9 am.");
  });
  it("sent, waiting, the second step, blocked, failed with WhatsApp's reason, unconfirmed", () => {
    expect(replyWords({ status: "sent", reason: "owner_approved" }, t, W, NOW)).toBe("Sent.");
    expect(replyWords({ status: "needs_approval", reason: "money" }, t, W, NOW)).toBe("Waiting for the owner's OK before it is sent.");
    expect(replyWords({ status: "needs_approval", reason: "auto_off", note: "mfa" }, t, W, NOW)).toMatch(/two-step code/);
    expect(replyWords({ status: "blocked", reason: "stopped" }, t, W, NOW)).toMatch(/.+/);
    expect(replyWords({ status: "failed", reason: "send_failed", failure: "window_closed" }, t, W, NOW)).toBe("The customer's 24 hours were over, so WhatsApp did not take it.");
    expect(replyWords({ status: "failed", reason: "send_failed", failure: null }, t, W, NOW)).toBe("It did not go. The reason is not known.");
    expect(replyWords({ status: "sent", reason: "x", note: "unconfirmed" }, t, W, NOW)).toBe("We could not confirm it. Check the chat before sending again.");
  });
});
