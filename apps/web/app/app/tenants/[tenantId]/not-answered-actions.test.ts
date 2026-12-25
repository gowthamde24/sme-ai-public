import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`REDIRECT ${to}`); } }));
const revalidatePath = vi.hoisted(() => vi.fn());
vi.mock("next/cache", () => ({ revalidatePath }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", accessToken: "tok" }) }));
const fetchTenant = vi.fn();
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: (...a: unknown[]) => fetchTenant(...a) }));
const source = vi.hoisted(() => ({ saveAnswer: vi.fn(), dropQuestion: vi.fn() }));
vi.mock("@/lib/not-answered/source", () => source);

import { ApiAuthError } from "@/lib/api/client";

import { answerQuestionAction, questionNotNeededAction } from "./not-answered-actions";

const T = "22222222-2222-4222-8222-222222222222";
const Q = "33333333-3333-4333-8333-333333333333";
beforeEach(() => {
  vi.clearAllMocks();
  fetchTenant.mockResolvedValue({ role: "admin" });
});

describe("the two moves of an unanswered question (Owner and Admin)", () => {
  it("an answer goes to the source with the app's language, and the page is read again", async () => {
    source.saveAnswer.mockResolvedValue({ ok: true, data: { question: "q", answer: "a", calls: "yes" } });
    expect(await answerQuestionAction(T, "te", Q, "Yes")).toMatchObject({ ok: true });
    expect(source.saveAnswer).toHaveBeenCalledWith("tok", T, Q, "Yes", "te");
    expect(revalidatePath).toHaveBeenCalledWith(`/app/tenants/${T}/ai-team/training`);
  });
  it("another role, a bad id and a wrong type never reach the source; a dead sign-in goes to the sign-in page", async () => {
    fetchTenant.mockResolvedValue({ role: "sales" });
    expect(await questionNotNeededAction(T, Q)).toEqual({ ok: false, error: "forbidden" });
    expect(await questionNotNeededAction(T, "x")).toEqual({ ok: false, error: "gone" });
    expect(await answerQuestionAction(T, "te", Q, 5)).toEqual({ ok: false, error: "empty" });
    expect(source.saveAnswer).not.toHaveBeenCalled();
    expect(source.dropQuestion).not.toHaveBeenCalled();
    fetchTenant.mockRejectedValue(new ApiAuthError("x"));
    await expect(questionNotNeededAction(T, Q)).rejects.toThrow("REDIRECT /login");
  });
});
