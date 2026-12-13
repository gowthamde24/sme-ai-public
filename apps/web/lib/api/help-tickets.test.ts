import { describe, expect, it } from "vitest";

import { parseHelpList, parseHelpTicket } from "./help-tickets";

const T = { id: "11111111-1111-4111-8111-111111111111", topic: "calls", state: "answered", created_at: "2026-12-12T10:00:00Z", last_message_at: "2026-12-12T11:00:00Z" };

describe("Get help: the API's answers (docs/contracts/help-tickets.md)", () => {
  it("reads the list and one question with its messages (the shop's and ours, never who of us)", () => {
    expect(parseHelpList({ items: [T] })).toEqual([{ id: T.id, topic: "calls", state: "answered", createdAt: T.created_at, lastMessageAt: T.last_message_at }]);
    const one = parseHelpTicket({ ticket: { ...T, messages: [{ id: "m1", from: "shop", body: "Calls are not coming", at: T.created_at }, { id: "m2", from: "stack19", body: "Looking now", at: T.last_message_at }] } });
    expect(one.messages.map((m) => m.from)).toEqual(["shop", "stack19"]);
    expect(Object.keys(one.messages[1])).not.toContain("staff");
  });
  it("refuses what the contract does not have", () => {
    expect(() => parseHelpList({ items: [{ ...T, state: "pending" }] })).toThrow();
    expect(() => parseHelpList({ items: [{ ...T, topic: "sales" }] })).toThrow();
    expect(() => parseHelpTicket({ ticket: { ...T, messages: [{ id: "m", from: "staff", body: "x", at: T.created_at }] } })).toThrow();
    expect(() => parseHelpList({})).toThrow();
  });
});
