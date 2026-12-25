import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({ role: "owner", create: vi.fn(), update: vi.fn(), set: vi.fn() }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ accessToken: "t" }) }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ role: m.role }) }));
vi.mock("@/lib/api/employee-copy", () => ({ createCopy: m.create, updateCopy: m.update, setAnsweredBy: m.set, getAnsweredLines: vi.fn() }));

import { answeredByAction, createCopyAction, loadLinesAction, updateCopyAction } from "./actions";

const T = "11111111-1111-4111-8111-111111111111";
const E = "22222222-2222-4222-8222-222222222222";
const input = { name: " Arjun ", gender: "male", voiceId: "te-dev", job: " Help. ", neverSay: [" free "], rules: ["refunds", "prices"] } as const;
beforeEach(() => {
  vi.stubEnv("EMPLOYEES", "1");
  vi.stubEnv("EMPLOYEE_COPY", "1");
  m.role = "owner";
  m.create.mockResolvedValue({ id: E, name: "first" });
  m.update.mockResolvedValue({ id: E, name: "second" });
  m.set.mockResolvedValue({ lines: [], callsAtOnce: 1 });
});
afterEach(() => {
  vi.unstubAllEnvs();
  vi.clearAllMocks();
});

describe("the moves of a copy", () => {
  it("cleans what it sends; a retry with a changed form writes the change too", async () => {
    expect(await createCopyAction(T, E, input, false)).toMatchObject({ ok: true, data: { name: "first" } });
    expect(m.create).toHaveBeenCalledWith("t", T, E, { name: "Arjun", gender: "male", voiceId: "te-dev", job: "Help.", neverSay: ["free"], rules: ["prices", "refunds"] });
    expect(m.update).not.toHaveBeenCalled();
    expect(await createCopyAction(T, E, input, true)).toMatchObject({ data: { name: "second" } });
  });
  it.each(["sales", "viewer"])("%s changes nothing", async (role) => {
    m.role = role;
    expect(await createCopyAction(T, E, input, false)).toEqual({ ok: false, error: "forbidden" });
    expect(await answeredByAction(T, E, null)).toEqual({ ok: false, error: "forbidden" });
    expect(await updateCopyAction(T, E, input)).toEqual({ ok: false, error: "forbidden" });
    expect(m.update).not.toHaveBeenCalled();
    expect(m.create).not.toHaveBeenCalled();
    expect(m.set).not.toHaveBeenCalled();
  });
  it("with the switch off nothing is asked", async () => {
    vi.stubEnv("EMPLOYEE_COPY", "");
    for (const out of [await createCopyAction(T, E, input, false), await answeredByAction(T, E, null), await loadLinesAction(T)]) expect(out).toEqual({ ok: false, error: "forbidden" });
    expect(m.create).not.toHaveBeenCalled();
  });
  it("Save on its own page writes everything of the copy's own together, and creates nothing", async () => {
    expect(await updateCopyAction(T, E, input)).toMatchObject({ ok: true, data: { name: "second" } });
    expect(m.update).toHaveBeenCalledWith("t", T, E, { name: "Arjun", gender: "male", voiceId: "te-dev", job: "Help.", neverSay: ["free"], rules: ["prices", "refunds"] });
    expect(m.create).not.toHaveBeenCalled();
    expect(await updateCopyAction(T, "x", input)).toEqual({ ok: false, error: "validation_error" });
  });
  it("a hostile form is refused here", async () => {
    for (const bad of [{ ...input, name: "" }, { ...input, gender: "x" }, { ...input, voiceId: "../x" }, { ...input, rules: ["all"] }, { ...input, job: "x".repeat(501) }, { ...input, neverSay: ["x".repeat(61)] }, null])
      expect(await createCopyAction(T, E, bad as never, false)).toEqual({ ok: false, error: "validation_error" });
    expect(await answeredByAction(T, "x", null)).toEqual({ ok: false, error: "validation_error" });
    expect(await answeredByAction(T, E, "x")).toEqual({ ok: false, error: "validation_error" });
  });
});
