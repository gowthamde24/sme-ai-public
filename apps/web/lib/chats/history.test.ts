import { beforeEach, describe, expect, it, vi } from "vitest";

import { parseTimeline } from "@/lib/api/customer-timeline";

const fetchTimeline = vi.fn();
vi.mock("@/lib/api/customer-timeline", async (orig) => ({ ...(await orig<typeof import("@/lib/api/customer-timeline")>()), fetchTimeline: (...a: unknown[]) => fetchTimeline(...a) }));

import { notInChat, readHistory } from "./history";

const row = (kind: string, detail: Record<string, unknown> = {}) => ({ kind, at: "2026-11-13T03:00:00Z", text: kind, target: { type: "x", id: "y" }, detail });
const page = (rows: unknown[], next: string | null = null) => parseTimeline({ items: rows, next_before: next });
const NEXT = "2026-11-01T00:00:00Z";
const messages = Array.from({ length: 100 }, () => row("message_in", { channel: "whatsapp" }));

describe("the history beside a chat", () => {
  beforeEach(() => {
    fetchTimeline.mockReset();
  });
  it("leaves out what the chat shows and keeps everything else, an e-mail too", () => {
    const kept = page([row("message_out", { channel: "whatsapp" }), row("message_in", { channel: "whatsapp" }), row("message_in", { channel: "instagram" }), row("message_in"), row("message_in", { channel: "email" }), ...["call", "arrival", "quote", "visit", "order", "follow_up", "outcome"].map((k) => row(k))]).items.filter(notInChat);
    expect(kept.map((i) => i.kind)).toEqual(["message_in", "call", "arrival", "quote", "visit", "order", "follow_up", "outcome"]);
  });
  it("reads older pages while messages fill them, so an old call is found", async () => {
    fetchTimeline.mockResolvedValueOnce(page(messages, NEXT)).mockResolvedValueOnce(page([row("call")]));
    expect((await readHistory("tok", "t", "l")).map((i) => i.kind)).toEqual(["call"]);
    expect(fetchTimeline).toHaveBeenLastCalledWith("tok", "t", "l", NEXT, 100);
  });
  it("one page when it has enough; three at most; an older page that fails keeps what was found; a first page that fails is a failed read", async () => {
    fetchTimeline.mockResolvedValue(page(Array.from({ length: 8 }, () => row("call")), NEXT));
    await readHistory("tok", "t", "l");
    expect(fetchTimeline).toHaveBeenCalledTimes(1);
    fetchTimeline.mockReset().mockResolvedValue(page(messages, NEXT));
    expect(await readHistory("tok", "t", "l")).toEqual([]);
    expect(fetchTimeline).toHaveBeenCalledTimes(3);
    fetchTimeline.mockReset().mockResolvedValueOnce(page([row("quote")], NEXT)).mockRejectedValueOnce(new Error("down"));
    expect((await readHistory("tok", "t", "l")).map((i) => i.kind)).toEqual(["quote"]);
    fetchTimeline.mockReset().mockRejectedValue(new Error("down"));
    await expect(readHistory("tok", "t", "l")).rejects.toThrow("down");
  });
});
