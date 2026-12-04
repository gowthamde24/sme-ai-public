import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const api = { getCallList: vi.fn(), addCallPerson: vi.fn(), setCallAgreement: vi.fn(), releaseCallPerson: vi.fn(), startCalls: vi.fn(), putOutgoingGoal: vi.fn() };
vi.mock("@/lib/api/call-list", async (orig) => ({ ...(await orig<typeof import("@/lib/api/call-list")>()), getCallList: (...a: unknown[]) => api.getCallList(...a), addCallPerson: (...a: unknown[]) => api.addCallPerson(...a), setCallAgreement: (...a: unknown[]) => api.setCallAgreement(...a), releaseCallPerson: (...a: unknown[]) => api.releaseCallPerson(...a), startCalls: (...a: unknown[]) => api.startCalls(...a), putOutgoingGoal: (...a: unknown[]) => api.putOutgoingGoal(...a) }));
let role = "owner";
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: async () => ({ role }) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", accessToken: "tok" }) }));

import { ApiRequestError } from "@/lib/api/client";
import { SAMPLE_CALL_LIST } from "@/lib/employees/outgoing";

import { addCallPersonAction, loadCallListAction, releaseCallPersonAction, saveOutgoingGoalAction, setCallAgreementAction, startCallsAction } from "./outgoing-actions";

const T = "22222222-2222-4222-8222-222222222222";
const E = "33333333-3333-4333-8333-333333333333";
const P = "44444444-4444-4444-8444-444444444444";
const LIST = { people: [], callingOn: false, hours: { from: "10:00", to: "21:00" } };
const person = { name: "Ravi", phone: "+919876543210", agreement: { how: "phone", agreedOn: "2026-11-30", words: null } };
const writes = () => [api.addCallPerson, api.setCallAgreement, api.releaseCallPerson, api.startCalls, api.putOutgoingGoal];
const everyWrite = () => [addCallPersonAction(T, E, person), setCallAgreementAction(T, E, P, person.agreement), releaseCallPersonAction(T, E, P), startCallsAction(T, E), saveOutgoingGoalAction(T, E, "invite them")];

beforeEach(() => {
  vi.clearAllMocks();
  role = "owner";
  api.getCallList.mockResolvedValue(LIST);
  api.putOutgoingGoal.mockResolvedValue({ id: E, name: "Meera", role_code: "custom", status: "on", is_default: false, outgoing: { goal: "invite them" } });
  vi.stubEnv("EMPLOYEES", "1");
  vi.stubEnv("OUTGOING_CALL_SCREENS", "1");
});
afterEach(() => vi.unstubAllEnvs());

describe("calls to people: the actions", () => {
  it("with the switch off, or AI employees off, nothing is read or written", async () => {
    for (const [k, v] of [["OUTGOING_CALL_SCREENS", ""], ["EMPLOYEES", ""]] as const) {
      vi.stubEnv(k, v);
      expect(await loadCallListAction(T, E)).toEqual({ ok: false, error: "forbidden" });
      for (const out of await Promise.all(everyWrite())) expect(out).toEqual({ ok: false, error: "forbidden" });
      vi.stubEnv(k, "1");
    }
    expect(api.getCallList).not.toHaveBeenCalled();
    for (const w of writes()) expect(w).not.toHaveBeenCalled();
  });

  it("mock shows the labelled made-up list and writes NOTHING", async () => {
    vi.stubEnv("OUTGOING_CALL_SCREENS", "mock");
    expect(await loadCallListAction(T, E)).toEqual({ ok: true, data: SAMPLE_CALL_LIST });
    for (const out of await Promise.all(everyWrite())) expect(out).toEqual({ ok: false, error: "forbidden" });
    for (const w of writes()) expect(w).not.toHaveBeenCalled();
    expect(api.getCallList).not.toHaveBeenCalled();
  });

  it("a Sales or Viewer account reads and changes nothing; an Admin may change the list but only the Owner starts calls", async () => {
    for (const r of ["sales", "viewer"]) {
      role = r;
      expect(await loadCallListAction(T, E)).toEqual({ ok: false, error: "forbidden" });
      for (const out of await Promise.all(everyWrite())) expect(out).toEqual({ ok: false, error: "forbidden" });
    }
    for (const w of writes()) expect(w).not.toHaveBeenCalled();
    role = "admin";
    expect(await addCallPersonAction(T, E, person)).toEqual({ ok: true, data: LIST });
    expect(await startCallsAction(T, E)).toEqual({ ok: false, error: "forbidden" });
    expect(api.startCalls).not.toHaveBeenCalled();
    role = "owner";
    expect(await startCallsAction(T, E)).toEqual({ ok: true, data: LIST });
    expect(api.startCalls).toHaveBeenCalledWith("tok", T, E);
  });

  it("checks what the browser sent before anything is written", async () => {
    expect(await addCallPersonAction(T, E, { ...person, name: "  " })).toEqual({ ok: false, error: "validation_error" });
    expect(await addCallPersonAction(T, E, { ...person, phone: "call me" })).toEqual({ ok: false, error: "not_indian_number" });
    for (const agreement of [null, { how: "phone", agreedOn: null }, { how: "text", agreedOn: "2026-11-30" }, { how: "phone", agreedOn: "2999-01-01" }, { agreedOn: "2026-11-30" }]) {
      expect(await addCallPersonAction(T, E, { ...person, agreement }), JSON.stringify(agreement)).toEqual({ ok: false, error: "validation_error" });
      expect(await setCallAgreementAction(T, E, P, agreement)).toEqual({ ok: false, error: "validation_error" });
    }
    expect(await releaseCallPersonAction(T, E, "nope")).toEqual({ ok: false, error: "validation_error" });
    expect(await saveOutgoingGoalAction(T, E, "hi")).toEqual({ ok: false, error: "too_short" });
    expect(await saveOutgoingGoalAction(T, E, "x".repeat(301))).toEqual({ ok: false, error: "too_long" });
    expect(await saveOutgoingGoalAction(T, E, 7)).toEqual({ ok: false, error: "validation_error" });
    for (const w of writes()) expect(w).not.toHaveBeenCalled();
  });

  it("an unticked agreement is sent as all nulls, words and all", async () => {
    await addCallPersonAction(T, E, { ...person, agreement: { how: null, agreedOn: null, words: "left over" } });
    expect(api.addCallPerson).toHaveBeenCalledWith("tok", T, E, { name: "Ravi", phone: "+919876543210", agreement: { how: null, agreedOn: null, words: null } });
  });

  it("hands the API's refusal back as a closed word", async () => {
    api.startCalls.mockRejectedValue(new ApiRequestError(409, "outbound_off", "x"));
    expect(await startCallsAction(T, E)).toEqual({ ok: false, error: "outbound_off" });
    api.putOutgoingGoal.mockRejectedValue(new ApiRequestError(422, "outgoing_goal_invalid", "x", "not_allowed"));
    expect(await saveOutgoingGoalAction(T, E, "collect the money")).toEqual({ ok: false, error: "not_allowed" });
  });
});
