import { beforeEach, describe, expect, it, vi } from "vitest";

const request = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), apiRequest: request }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { dropQuestion, readQuestions, saveAnswer } from "./source";

const T = "22222222-2222-4222-8222-222222222222";
const Q = "33333333-3333-4333-8333-333333333333";
const ROW = { id: Q, question: "Parking?", topic: null, times: 2, asked_at: "2026-12-24T10:20:00+00:00", sources: ["whatsapp"], about_price: false, note: null };

beforeEach(() => {
  request.mockReset();
  vi.unstubAllEnvs();
});

describe("where the unanswered questions come from", () => {
  it("off (the default): no card, nothing is asked or saved", async () => {
    vi.stubEnv("COULD_NOT_ANSWER", "");
    expect(await readQuestions("t", T)).toBeNull();
    expect(await saveAnswer("t", T, Q, "Yes", "en")).toEqual({ ok: false, error: "down" });
    expect(await dropQuestion("t", T, Q)).toEqual({ ok: false, error: "down" });
    expect(request).not.toHaveBeenCalled();
  });
  it("mock: two made-up questions, nothing leaves", async () => {
    vi.stubEnv("COULD_NOT_ANSWER", "mock");
    expect(await readQuestions("t", T)).toMatchObject({ mock: true, items: [{ times: 3 }, { aboutPrice: true }] });
    expect(await saveAnswer("t", T, Q, "Yes", "en")).toMatchObject({ ok: true });
    expect(request).not.toHaveBeenCalled();
  });
  it("the API: read and checked; its own switch off (404) = no card; another failure is said; a dead sign-in is passed on", async () => {
    vi.stubEnv("COULD_NOT_ANSWER", "1");
    request.mockResolvedValueOnce({ items: [ROW] });
    expect(await readQuestions("t", T)).toEqual({ mock: false, items: [{ id: Q, question: "Parking?", topic: null, times: 2, askedAt: ROW.asked_at, sources: ["whatsapp"], aboutPrice: false, note: null }] });
    expect(request).toHaveBeenCalledWith(`/v1/tenants/${T}/ai-assistant/questions`, "t");
    request.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    expect(await readQuestions("t", T)).toBeNull();
    request.mockResolvedValueOnce({ items: [{ ...ROW, id: "x" }] });
    expect(await readQuestions("t", T)).toBe("down");
    request.mockRejectedValueOnce(new ApiAuthError("x"));
    await expect(readQuestions("t", T)).rejects.toBeInstanceOf(ApiAuthError);
  });
  it("an answer is sent trimmed; every refusal is a closed word", async () => {
    vi.stubEnv("COULD_NOT_ANSWER", "1");
    request.mockResolvedValueOnce({ question: "Parking?", answer: "Yes", calls: "price_list" });
    expect(await saveAnswer("t", T, Q, " Yes ", "te")).toEqual({ ok: true, data: { question: "Parking?", answer: "Yes", calls: "price_list" } });
    expect(request).toHaveBeenCalledWith(`/v1/tenants/${T}/ai-assistant/questions/${Q}/answer`, "t", { method: "POST", body: JSON.stringify({ answer: "Yes", language: "te" }) });
    for (const [status, code, word] of [[422, "answer_not_allowed", "not_allowed"], [422, "notes_full", "notes_full"], [422, "not_for_schools", "personal"], [409, "context_changed", "changed"], [404, "not_found", "gone"], [403, "forbidden", "forbidden"], [422, "validation_error", "empty"], [500, "x", "down"]] as const) {
      request.mockRejectedValueOnce(new ApiRequestError(status, code, "x"));
      expect(await saveAnswer("t", T, Q, "Yes", "en")).toEqual({ ok: false, error: word });
    }
    request.mockClear();
    for (const bad of [" a ", "x".repeat(301)]) expect(await saveAnswer("t", T, Q, bad, "en")).toEqual({ ok: false, error: "empty" });
    expect(request).not.toHaveBeenCalled();
  });
});
