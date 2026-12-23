import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";

const T = "11111111-1111-4111-8111-111111111111";
const L = "22222222-2222-4222-8222-222222222222";
const M = "33333333-3333-4333-8333-333333333333";
const h = vi.hoisted(() => ({ api: vi.fn() }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`NEXT_REDIRECT:${to}`); } }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", email: "e@example.test", accessToken: "tok" }) }));
vi.mock("@/lib/api/outbox", async (orig) => {
  const real = await orig<typeof import("@/lib/api/outbox")>();
  const wrap = (n: string) => (...a: unknown[]) => h.api(n, ...a);
  return { ...real, submitOutboxMessage: wrap("submit"), approveOutboxMessage: wrap("approve"), rejectOutboxMessage: wrap("reject"), getOutboxMessage: wrap("get") };
});
vi.mock("@/lib/api/whatsapp", async (orig) => {
  const real = await orig<typeof import("@/lib/api/whatsapp")>();
  const wrap = (n: string) => (...a: unknown[]) => h.api(n, ...a);
  return { ...real, getThread: wrap("thread"), markConversationRead: wrap("read") };
});

import { approveChatMessageAction, markReadAction, refreshThreadAction, rejectChatMessageAction, replyAction, replyStateAction } from "./actions";

const message = (status: string, reason: string) => ({ message: { status, reason }, replayed: false, dispatched: null });
beforeEach(() => h.api.mockReset().mockResolvedValue(message("sent", "auto_allowed")));

describe("the chat actions", () => {
  it("what became of a reply: its state; not there = none; anything else that fails is never 'none'", async () => {
    h.api.mockResolvedValueOnce({ status: "sent" });
    expect(await replyStateAction(T, M)).toEqual({ ok: true, data: "sent" });
    expect(h.api).toHaveBeenLastCalledWith("get", "tok", T, M);
    h.api.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    expect(await replyStateAction(T, M)).toEqual({ ok: true, data: "none" });
    h.api.mockRejectedValueOnce(new ApiRequestError(503, "unavailable", "x"));
    expect(await replyStateAction(T, M)).toMatchObject({ ok: false });
    expect(await replyStateAction(T, "x")).toMatchObject({ ok: false, kind: "invalid" });
  });
  it("a reply is a new outbox message with the words, the language and the category 'reply to inbound'; the answer is the state and the reason only", async () => {
    expect(await replyAction(T, L, M, "  Yes, we have.  ", "te")).toMatchObject({ ok: true, data: { status: "sent", reason: "auto_allowed" } });
    expect(h.api).toHaveBeenCalledWith("submit", "tok", T, { messageId: M, leadId: L, text: "Yes, we have.", language: "te", category: "reply_to_inbound" });
  });
  it("one press (the Owner or an Admin): a plain saved reply is approved on the same id; a flagged one stays waiting; without sendNow it only waits", async () => {
    const saved = (flags: string[], reason = "auto_off") => ({ message: { id: M, status: "needs_approval", reason, flags, source: "owner", model_flagged: false, uncertain: false, edited_at: null, scheduled_for: null, failure_code: null }, replayed: false, dispatched: null });
    h.api.mockResolvedValueOnce(saved([])).mockResolvedValueOnce({ message: { status: "queued", reason: "owner_approved", scheduled_for: "2099-01-01T03:30:00Z", failure_code: null }, dispatched: null });
    expect(await replyAction(T, L, M, "Come on Saturday.", "en", true)).toEqual({ ok: true, data: { status: "queued", reason: "owner_approved", scheduledFor: "2099-01-01T03:30:00Z", failure: null, note: null } });
    expect(h.api).toHaveBeenLastCalledWith("approve", "tok", T, M);
    h.api.mockReset().mockResolvedValueOnce(saved(["money"], "money"));
    expect(await replyAction(T, L, M, "It is ₹8,000.", "en", true)).toMatchObject({ ok: true, data: { status: "needs_approval", reason: "money" } });
    expect(h.api).toHaveBeenCalledTimes(1);
    h.api.mockReset().mockResolvedValueOnce(saved([]));
    expect(await replyAction(T, L, M, "Come on Saturday.", "en")).toMatchObject({ ok: true, data: { status: "needs_approval", reason: "auto_off" } });
    expect(h.api).toHaveBeenCalledTimes(1);
  });
  it("one press: the second step is said; a lost answer is read again; if that fails too it is unconfirmed", async () => {
    const saved = { message: { id: M, status: "needs_approval", reason: "auto_off", flags: [], source: "owner", model_flagged: false, uncertain: false, edited_at: null, scheduled_for: null, failure_code: null }, replayed: false, dispatched: null };
    h.api.mockResolvedValueOnce(saved).mockRejectedValueOnce(new ApiRequestError(403, "mfa_required", "x"));
    expect(await replyAction(T, L, M, "Come on Saturday.", "en", true)).toMatchObject({ ok: true, data: { status: "needs_approval", note: "mfa" } });
    h.api.mockReset().mockResolvedValueOnce(saved).mockRejectedValueOnce(new Error("lost")).mockRejectedValueOnce(new Error("down"));
    expect(await replyAction(T, L, M, "Come on Saturday.", "en", true)).toMatchObject({ ok: true, data: { note: "unconfirmed" } });
  });
  it("approving sends it, declining blocks it; each answers the state and the reason", async () => {
    h.api.mockResolvedValueOnce(message("queued", "owner_approved"));
    expect(await approveChatMessageAction(T, M)).toMatchObject({ ok: true, data: { status: "queued", reason: "owner_approved" } });
    expect(h.api).toHaveBeenLastCalledWith("approve", "tok", T, M);
    h.api.mockResolvedValueOnce(message("blocked", "owner_rejected"));
    expect(await rejectChatMessageAction(T, M)).toMatchObject({ ok: true, data: { status: "blocked", reason: "owner_rejected" } });
  });
  it("reads the thread again and marks it read", async () => {
    h.api.mockResolvedValueOnce({ lead_id: L });
    expect(await refreshThreadAction(T, L)).toMatchObject({ ok: true });
    expect(h.api).toHaveBeenLastCalledWith("thread", "tok", T, L);
    expect(await markReadAction(T, L)).toEqual({ ok: true, data: null });
    expect(h.api).toHaveBeenLastCalledWith("read", "tok", T, L);
  });
  it.each([["", "en"], ["   ", "en"], ["x".repeat(1001), "en"], ["Hello", "fr"]])("refuses the reply %j in %j before asking", async (text, language) => {
    expect(await replyAction(T, L, M, text, language)).toMatchObject({ ok: false, kind: "invalid" });
    expect(h.api).not.toHaveBeenCalled();
  });
  it("refuses ids that are not uuids", async () => {
    for (const r of [await replyAction(T, "x", M, "Hello", "en"), await approveChatMessageAction(T, "x"), await refreshThreadAction("x", L)]) expect(r).toMatchObject({ ok: false, kind: "invalid" });
    expect(h.api).not.toHaveBeenCalled();
  });
  it("say a refusal in words and keep the closed code", async () => {
    h.api.mockRejectedValueOnce(new ApiRequestError(403, "mfa_required", "x"));
    expect(await approveChatMessageAction(T, M)).toMatchObject({ ok: false, kind: "mfa", mfa: true });
    h.api.mockRejectedValueOnce(new ApiRequestError(429, "rate_limited", "x", undefined, undefined, 9));
    expect(await replyAction(T, L, M, "Hello", "en")).toMatchObject({ ok: false, kind: "rate_limited", retryAfter: 9 });
    h.api.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    expect(await refreshThreadAction(T, L)).toMatchObject({ ok: false, kind: "not_found" });
  });
});
