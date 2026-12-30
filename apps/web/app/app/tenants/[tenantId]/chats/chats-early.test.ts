import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiAuthError } from "@/lib/api/client";

const listConversations = vi.fn();
const listOutboxApprovals = vi.fn();
const getOutboxSettings = vi.fn();
const readOffList = vi.fn();
vi.mock("@/lib/api/whatsapp", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/whatsapp")>()), listConversations: (...a: unknown[]) => listConversations(...a) }));
vi.mock("@/lib/api/outbox", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/outbox")>()), listOutboxApprovals: (...a: unknown[]) => listOutboxApprovals(...a), getOutboxSettings: (...a: unknown[]) => getOutboxSettings(...a) }));
vi.mock("@/lib/chats/assistant-switch", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/chats/assistant-switch")>()), readOffList: () => readOffList() }));

import { startChatsV6Reads } from "./chats-v6-data";

const T = "22222222-2222-4222-8222-222222222222";
beforeEach(() => {
  vi.clearAllMocks();
  listConversations.mockResolvedValue({ conversations: [], next_before: null });
  listOutboxApprovals.mockResolvedValue({ items: [] });
  getOutboxSettings.mockResolvedValue({});
  readOffList.mockResolvedValue([]);
});

describe("startChatsV6Reads (job fast-taps): the page's reads start at once, beside the workspace read", () => {
  it("asks for the chats, the waiting replies, the switch list and the sending settings in the same breath, before anything is awaited", () => {
    startChatsV6Reads({ token: "tok", tenantId: T, searchParams: {} });
    expect(listConversations).toHaveBeenCalledWith("tok", T, { limit: 50, before: null });
    expect(listOutboxApprovals).toHaveBeenCalledWith("tok", T, { limit: 50 });
    expect(getOutboxSettings).toHaveBeenCalledWith("tok", T);
    expect(readOffList).toHaveBeenCalledTimes(1);
  });
  it("passes a good ?before= and drops a bad one, as the page did", () => {
    startChatsV6Reads({ token: "tok", tenantId: T, searchParams: { before: "2026-10-12T07:00:00Z" } });
    expect(listConversations).toHaveBeenLastCalledWith("tok", T, { limit: 50, before: "2026-10-12T07:00:00Z" });
    startChatsV6Reads({ token: "tok", tenantId: T, searchParams: { before: "../../x" } });
    expect(listConversations).toHaveBeenLastCalledWith("tok", T, { limit: 50, before: null });
  });
  it("a read that fails is a result to draw, not a rejection that nobody awaits", async () => {
    listOutboxApprovals.mockRejectedValue(new Error("down"));
    const r = startChatsV6Reads({ token: "tok", tenantId: T, searchParams: {} });
    await expect(r.approvals).resolves.toMatchObject({ ok: false });
  });
  it("an expired session makes the early reads reject, and none of them is an unhandled rejection before the page awaits it (the viewer's never is)", async () => {
    const unhandled: unknown[] = [];
    const on = (e: unknown) => unhandled.push(e);
    process.on("unhandledRejection", on);
    try {
      listConversations.mockRejectedValue(new ApiAuthError("x"));
      listOutboxApprovals.mockRejectedValue(new ApiAuthError("x"));
      getOutboxSettings.mockRejectedValue(new ApiAuthError("x"));
      readOffList.mockRejectedValue(new ApiAuthError("x"));
      const r = startChatsV6Reads({ token: "tok", tenantId: T, searchParams: {} });
      await new Promise((resolve) => setTimeout(resolve, 20));
      expect(unhandled).toEqual([]);
      await expect(r.list).rejects.toBeInstanceOf(ApiAuthError); // (still raised where the page awaits it)
    } finally {
      process.off("unhandledRejection", on);
    }
  });
});
