import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ role: "owner", test: vi.fn(), mode: "on" }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`redirect ${to}`); } }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "tok", id: "u" }) }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "te" }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ role: h.role }) }));
const jar = vi.hoisted(() => ({ value: {} as Record<string, unknown> }));
vi.mock("@/lib/mock/jar", () => ({ readJar: async (_n: string, parse: (v: unknown) => unknown, fb: unknown) => parse(jar.value) ?? fb, writeJar: async (_n: string, v: Record<string, unknown>) => ((jar.value = v), true) }));
vi.mock("@/lib/context/server", () => ({ contextMode: () => h.mode, apiFor: () => ({ test: (...a: unknown[]) => h.test(...a) }) }));

import { askSetupAction, markSetupAction } from "./setup-actions";

const T = "11111111-1111-4111-8111-111111111111";
beforeEach(() => {
  h.role = "owner";
  h.mode = "on";
  h.test.mockReset().mockResolvedValue({ ok: true, data: { answer: "We open at 10.", language: "te", used: [], wouldHandOver: false, reason: null } });
});

describe("askSetupAction (guided setup v1, 'try it')", () => {
  it("asks the notes test once, in the screen's language, and gives back the answer", async () => {
    expect(await askSetupAction(T, "  When do you open?  ")).toEqual({ ok: true, answer: "We open at 10.", handOver: false });
    expect(h.test).toHaveBeenCalledWith("When do you open?", "te");
  });
  it("Owner and Admin only; an empty question, a bad workspace id or the test switched off send nothing", async () => {
    h.role = "sales";
    expect(await askSetupAction(T, "x")).toEqual({ ok: false, error: "role" });
    h.role = "owner";
    expect(await askSetupAction(T, " ")).toEqual({ ok: false, error: "invalid" });
    expect(await askSetupAction("nope", "x")).toEqual({ ok: false, error: "invalid" });
    h.mode = "off";
    expect(await askSetupAction(T, "x")).toEqual({ ok: false, error: "failed" });
    expect(h.test).not.toHaveBeenCalled();
  });
  it("a refusal is a closed word (the API's English is never passed on)", async () => {
    h.test.mockResolvedValue({ ok: false, error: "slow" });
    expect(await askSetupAction(T, "x")).toEqual({ ok: false, error: "slow" });
    h.test.mockResolvedValue({ ok: false, error: "schools_fees" });
    expect(await askSetupAction(T, "x")).toEqual({ ok: false, error: "failed" });
  });
});

describe("markSetupAction (Today's button learns how far the Owner got)", () => {
  beforeEach(() => {
    jar.value = {};
  });
  it("keeps started, then done; 'started' never replaces done or skipped (opening the setup again is not starting over)", async () => {
    expect(await markSetupAction(T, "started")).toEqual({ ok: true, progress: "started" });
    expect(jar.value).toEqual({ [T]: "started" });
    expect(await markSetupAction(T, "done")).toEqual({ ok: true, progress: "done" });
    expect(await markSetupAction(T, "started")).toEqual({ ok: true, progress: "done" });
    expect(jar.value).toEqual({ [T]: "done" });
  });
  it("Owner and Admin only; an unknown state is refused", async () => {
    h.role = "sales";
    expect(await markSetupAction(T, "done")).toEqual({ ok: false });
    h.role = "owner";
    expect(await markSetupAction(T, "new")).toEqual({ ok: false });
    expect(jar.value).toEqual({});
  });
});
