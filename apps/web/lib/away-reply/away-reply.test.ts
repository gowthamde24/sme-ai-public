import { beforeEach, describe, expect, it, vi } from "vitest";

const request = vi.fn();
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => request(...a) }));
const jar = vi.hoisted(() => new Map<string, string>());
vi.mock("next/headers", () => ({ cookies: async () => ({ get: (k: string) => (jar.has(k) ? { name: k, value: jar.get(k) } : undefined), set: (k: string, v: string, o?: { maxAge?: number }) => (o?.maxAge === 0 ? jar.delete(k) : jar.set(k, v)) }) }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { changeAwayReply, readAwayReply } from "./source";
import { cleanInput, parseAwayReply } from "./types";

const T = "66666666-6666-4666-8666-666666666666";
const CTX = { token: "tok", tenantId: T };
const API = { enabled: true, texts: { te: "మా మాట", en: "  ", xx: "no" }, defaults: { en: "E", te: "T", hi: "H", kn: "K" }, changed_at: "2026-12-09T10:00:00Z", sent_today: 4, daily_limit: 200 };
beforeEach(() => {
  jar.clear();
  request.mockReset();
  vi.unstubAllEnvs();
});

describe("the away message as the API sends it", () => {
  it("keeps the Owner's words per language (an empty one is not kept), the built-in sentences and the counts; refuses what is not a switch", () => {
    expect(parseAwayReply(API)).toEqual({ enabled: true, texts: { te: "మా మాట" }, defaults: { en: "E", te: "T", hi: "H", kn: "K" }, changedAt: "2026-12-09T10:00:00Z", sentToday: 4, dailyLimit: 200 });
    expect(parseAwayReply({ enabled: "yes" })).toBeNull();
    expect(parseAwayReply(null)).toBeNull();
    expect(parseAwayReply({ enabled: false })).toMatchObject({ texts: {}, sentToday: 0, defaults: { en: "" } });
  });
  it("what the screen sends: the switch and only the boxes with words (trimmed, at most 500 characters)", () => {
    expect(cleanInput({ enabled: true, texts: { te: " హలో ", en: "", hi: "   " } })).toEqual({ enabled: true, texts: { te: "హలో" } });
    expect(cleanInput({ enabled: true, texts: { en: "x".repeat(501) } })).toBeNull();
    expect(cleanInput({ enabled: "on", texts: {} })).toBeNull();
    expect(cleanInput({ enabled: true, texts: { en: 5 } })).toBeNull();
  });
});

describe("reading and changing it", () => {
  it("is not there unless the flag is set", async () => {
    expect(await readAwayReply(CTX)).toEqual({ mode: "off" });
    expect(await changeAwayReply(CTX, { enabled: true, texts: {} })).toEqual({ ok: false, error: "not_available" });
    expect(request).not.toHaveBeenCalled();
  });
  it("goes to the workspace's own away-reply route; PUT sends the switch and the words", async () => {
    vi.stubEnv("AWAY_REPLY_SCREENS", "1");
    request.mockResolvedValueOnce(API).mockResolvedValueOnce({ ...API, enabled: false });
    expect((await readAwayReply(CTX)).mode).toBe("ok");
    expect(request.mock.calls[0][0]).toBe(`/v1/tenants/${T}/ai-assistant/away-reply`);
    const r = await changeAwayReply(CTX, { enabled: false, texts: { en: "Back soon" } });
    expect(r).toMatchObject({ ok: true, data: { enabled: false } });
    expect(request.mock.calls[1][2]).toMatchObject({ method: "PUT", body: JSON.stringify({ enabled: false, texts: { en: "Back soon" } }) });
  });
  it("each refusal is a closed word; a bad input never reaches the API; an expired sign-in is thrown", async () => {
    vi.stubEnv("AWAY_REPLY_SCREENS", "1");
    const ok = { enabled: true, texts: {} };
    request.mockRejectedValueOnce(new ApiRequestError(403, "mfa_required", "x"));
    expect(await changeAwayReply(CTX, ok)).toEqual({ ok: false, error: "mfa" });
    request.mockRejectedValueOnce(new ApiRequestError(503, "away_reply_unavailable", "x"));
    expect(await changeAwayReply(CTX, ok)).toEqual({ ok: false, error: "not_available" });
    request.mockRejectedValueOnce(new ApiRequestError(403, "forbidden", "x"));
    expect(await changeAwayReply(CTX, ok)).toEqual({ ok: false, error: "forbidden" });
    request.mockRejectedValueOnce(new ApiRequestError(422, "validation", "x"));
    expect(await changeAwayReply(CTX, ok)).toEqual({ ok: false, error: "invalid" });
    request.mockRejectedValueOnce(new Error("boom"));
    expect(await changeAwayReply(CTX, ok)).toEqual({ ok: false, error: "down" });
    request.mockReset();
    expect(await changeAwayReply(CTX, { enabled: true, texts: { en: "x".repeat(501) } })).toEqual({ ok: false, error: "invalid" });
    expect(request).not.toHaveBeenCalled();
    request.mockRejectedValueOnce(new ApiAuthError());
    await expect(changeAwayReply(CTX, ok)).rejects.toBeInstanceOf(ApiAuthError);
  });
  it("mock mode keeps only the switch and answers made-up counts with the built-in sentences", async () => {
    vi.stubEnv("AWAY_REPLY_SCREENS", "mock");
    const first = await readAwayReply(CTX);
    expect(first).toMatchObject({ mode: "ok", data: { enabled: false, sentToday: 0 } });
    const r = await changeAwayReply(CTX, { enabled: true, texts: { te: "హలో" } });
    expect(r).toMatchObject({ ok: true, data: { enabled: true, texts: { te: "హలో" }, sentToday: 3 } });
    expect(await readAwayReply(CTX)).toMatchObject({ mode: "ok", data: { enabled: true } });
    expect(request).not.toHaveBeenCalled();
  });
});
