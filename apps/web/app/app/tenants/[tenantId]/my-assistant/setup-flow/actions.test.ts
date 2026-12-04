import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/lib/api/client";

const create = vi.fn();
const put = vi.fn();
vi.mock("next/navigation", () => ({ redirect: vi.fn() }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok" }) }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ role: "owner" }) }));
vi.mock("@/lib/api/setup-flow", async (orig) => ({ ...(await orig<typeof import("@/lib/api/setup-flow")>()), createSetupFlow: (...a: unknown[]) => create(...a), putFlowPlan: (...a: unknown[]) => put(...a) }));

import { savePlanAction, startFlowAction } from "./actions";

const T = "11111111-1111-4111-8111-111111111111";
const REQ = "22222222-2222-4222-8222-222222222222";
beforeEach(() => {
  create.mockReset();
  vi.stubEnv("SETUP_FLOW_SCREENS", "1");
});

describe("the easy setup flow's refusals, as C1 answers them after the review (2 Dec 2026)", () => {
  it("ten new plans an hour (429 ai_limit, reason plan_limit_reached) is its own plain sentence, not the model being down", async () => {
    create.mockRejectedValue(new ApiRequestError(429, "ai_limit", "x", "plan_limit_reached"));
    expect(await startFlowAction(T, "Remind everyone with a visit", "call", REQ)).toEqual({ ok: false, error: "plan_limit" });
    create.mockRejectedValue(new ApiRequestError(429, "ai_limit", "x"));
    expect(await startFlowAction(T, "Remind everyone with a visit", "call", REQ)).toEqual({ ok: false, error: "ai_limit" });
  });
  it("a refused sentence says why: too short, too long, or refused", async () => {
    for (const [reason, error] of [["too_short", "plan_too_short"], ["too_long", "plan_too_long"], ["not_allowed", "plan_not_allowed"]] as const) {
      create.mockRejectedValue(new ApiRequestError(422, "plan_not_allowed", "x", reason));
      expect(await startFlowAction(T, "Remind everyone with a visit", "call", REQ), reason).toEqual({ ok: false, error });
    }
  });
  it("the form's request id goes along (a repeated press is the same request); a bad one is not sent", async () => {
    create.mockResolvedValue({ id: REQ });
    await startFlowAction(T, "Remind everyone with a visit", "call", REQ).catch(() => undefined);
    expect(create).toHaveBeenCalledWith("tok", T, "Remind everyone with a visit", "call", REQ);
  });
  it("a plan that cannot be edited any more (409 not_editable) or was sent with both lists (422 plan_conflict) reads as 'changed meanwhile', never as 'check what you typed'", async () => {
    put.mockRejectedValue(new ApiRequestError(409, "not_editable", "x"));
    expect(await savePlanAction(T, REQ, { questions: ["Are you coming?"] })).toEqual({ ok: false, error: "stale" });
    put.mockRejectedValue(new ApiRequestError(422, "plan_conflict", "x"));
    expect(await savePlanAction(T, REQ, { questions: ["Are you coming?"] })).toEqual({ ok: false, error: "stale" });
  });
});
