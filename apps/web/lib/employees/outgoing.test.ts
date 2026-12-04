import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import * as client from "@/lib/api/client";
import { addCallPerson, callRefusalOf, parseCallList, parseCallPerson, releaseCallPerson, putOutgoingGoal, setCallAgreement } from "@/lib/api/call-list";
import { parseEmployee } from "@/lib/api/employees";
import { parseServerMessage, startMessage } from "@/lib/browser-voice/protocol";

import { NO_AGREEMENT, agreementProblem, indianMobile, todayInIndia } from "./outgoing";

const T = "22222222-2222-4222-8222-222222222222";
const E = "33333333-3333-4333-8333-333333333333";
const P = "44444444-4444-4444-8444-444444444444";
const row = { id: P, contact_id: null, name: "Ravi", phone_hint: "••••3210", agreement: { how: "phone", agreed_on: "2026-11-30", words: null }, ready: true, blocked: null, result: null };

describe("the call list as the API sends it", () => {
  it("reads people, whether calling is on, and the hours", () => {
    const list = parseCallList({ people: [row, { ...row, ready: false, blocked: "no_agreement", agreement: null, result: { state: "called", reply: "maybe", note: "later", at: "2026-12-01T05:00:00Z" } }], calling: { on: false, reason: "not_switched_on" }, hours: { from: "10:00", to: "21:00", zone: "India time" } });
    expect(list.callingOn).toBe(false);
    expect(list.hours).toEqual({ from: "10:00", to: "21:00" });
    expect(list.people[1]).toMatchObject({ ready: false, blocked: "no_agreement", agreement: null, result: { state: "called", reply: "maybe", note: "later" } });
  });
  it("only a real true switches calling on", () => {
    for (const on of ["true", 1, null, undefined]) expect(parseCallList({ people: [], calling: { on }, hours: { from: "10:00", to: "21:00" } }).callingOn).toBe(false);
  });
  it("a person with ANY reason against them is never ready, and a reason this screen does not know is 'other'", () => {
    expect(parseCallPerson({ ...row, ready: true, blocked: "enquiry_too_old" })).toMatchObject({ ready: false, blocked: "other" });
    expect(parseCallPerson({ ...row, ready: true, blocked: "do_not_call" })).toMatchObject({ ready: false, blocked: "do_not_call" });
    expect(parseCallPerson(row)).toMatchObject({ ready: true, blocked: null });
    expect(() => parseCallPerson({ ...row, ready: "yes" })).toThrow();
  });
  it("an employee has `outgoing` only when the API sends it", () => {
    const base = { id: E, name: "Meera", role_code: "custom", status: "on", is_default: false };
    expect(parseEmployee(base)).not.toHaveProperty("outgoing");
    expect(parseEmployee({ ...base, outgoing: null })).not.toHaveProperty("outgoing");
    expect(parseEmployee({ ...base, outgoing: { goal: null } }).outgoing).toEqual({ goal: null });
    expect(parseEmployee({ ...base, outgoing: { goal: "invite them" } }).outgoing).toEqual({ goal: "invite them" });
  });
});

describe("the calls to the API", () => {
  const api = vi.spyOn(client, "apiRequest");
  beforeEach(() => api.mockReset().mockResolvedValue(row));
  it("uses the contract's routes and words; removing a person is a POST to .../release (our API has no DELETE routes)", async () => {
    await addCallPerson("tok", T, E, { name: "Ravi", phone: "+919876543210", agreement: { how: "message", agreedOn: "2026-11-30", words: "yes" } });
    expect(api).toHaveBeenLastCalledWith(`/v1/tenants/${T}/employees/${E}/call-list/people`, "tok", { method: "POST", body: JSON.stringify({ name: "Ravi", phone: "+919876543210", agreement: { how: "message", agreed_on: "2026-11-30", words: "yes" } }) });
    await setCallAgreement("tok", T, E, P, NO_AGREEMENT);
    expect(api).toHaveBeenLastCalledWith(`/v1/tenants/${T}/employees/${E}/call-list/people/${P}`, "tok", { method: "PUT", body: JSON.stringify({ agreement: { how: null, agreed_on: null, words: null } }) });
    await releaseCallPerson("tok", T, E, P);
    expect(api).toHaveBeenLastCalledWith(`/v1/tenants/${T}/employees/${E}/call-list/people/${P}/release`, "tok", { method: "POST" });
    await putOutgoingGoal("tok", T, E, "invite them");
    expect(api).toHaveBeenLastCalledWith(`/v1/tenants/${T}/employees/${E}`, "tok", { method: "PUT", body: JSON.stringify({ outgoing: { goal: "invite them" } }) });
  });
  it("an id that is not one is never put into an address", async () => {
    await expect(releaseCallPerson("tok", T, E, "../start")).rejects.toThrow();
    expect(api).not.toHaveBeenCalled();
  });
  it("a refusal is one closed word, from the reason or the code", () => {
    const e = (status: number, code: string, reason?: string) => callRefusalOf(new ApiRequestError(status, code, "x", reason)).error;
    expect(e(422, "outgoing_goal_invalid", "not_allowed")).toBe("not_allowed");
    expect(e(422, "not_indian_number")).toBe("not_indian_number");
    expect(e(409, "outbound_off")).toBe("outbound_off");
    expect(e(409, "nobody_ready")).toBe("nobody_ready");
    expect(e(403, "mfa_required")).toBe("mfa_required");
    expect(e(403, "x")).toBe("forbidden");
    expect(e(429, "rate_limited")).toBe("rate_limited");
    expect(e(404, "x")).toBe("not_found");
    expect(e(422, "x", "something_new")).toBe("validation_error");
    expect(e(500, "x")).toBe("unavailable");
    expect(() => callRefusalOf(new ApiAuthError("x"))).toThrow(ApiAuthError);
  });
});

describe("the owner's inputs", () => {
  it("writes an Indian mobile as +91XXXXXXXXXX however it was typed, and leaves anything else as typed", () => {
    for (const typed of ["98765 43210", "+91 98765-43210", "09876543210", "919876543210", "(+91) 9876543210"]) expect(indianMobile(typed), typed).toBe("+919876543210");
    expect(indianMobile("+44 20 7946 0000")).toBe("+442079460000");
    expect(indianMobile("12345")).toBe("12345");
  });
  it("an agreement is complete with how AND a real day that is not in the future; none at all is allowed (listed, not called)", () => {
    const at = (how: "phone" | null, agreedOn: string | null) => agreementProblem({ how, agreedOn, words: null }, "2026-12-01");
    expect(at(null, null)).toBeNull();
    expect(at("phone", "2026-12-01")).toBeNull();
    for (const [how, day] of [["phone", null], [null, "2026-11-30"], ["phone", "2026-12-02"], ["phone", "2026-02-30"], ["phone", "30/11/2026"]] as const) expect(at(how, day), `${how} ${day}`).toBe("incomplete");
    expect(todayInIndia(new Date("2026-11-30T19:00:00Z"))).toBe("2026-12-01");
  });
});

describe("the practice socket, rehearsing an outgoing call", () => {
  it("the first message asks to rehearse only in a practice call, with the person's name or null", () => {
    const first = (extra: Parameters<typeof startMessage>[2]) => JSON.parse(startMessage("tok", "te", extra));
    expect(first({ mode: "practice_call", employeeId: E, rehearse: { personName: " Ravi " } })).toMatchObject({ mode: "practice_call", employee_id: E, rehearse: "outgoing", person_name: "Ravi" });
    expect(first({ mode: "practice_call", employeeId: E, rehearse: { personName: null } })).toMatchObject({ rehearse: "outgoing", person_name: null });
    for (const extra of [{ mode: "practice_call" as const }, { mode: "live" as const, rehearse: { personName: "Ravi" } }, { rehearse: { personName: "Ravi" } }]) {
      expect(first(extra)).not.toHaveProperty("rehearse");
      expect(first(extra)).not.toHaveProperty("person_name");
    }
  });
  it("reads each field of practice_outcome on its own; an unknown reply is not one", () => {
    const m = (o: Record<string, unknown>) => parseServerMessage(JSON.stringify({ type: "practice_outcome", ...o }));
    expect(m({ reply: "maybe", note: " will tell tomorrow " })).toEqual({ type: "practice_outcome", reply: { answer: "maybe", note: "will tell tomorrow" } });
    expect(m({ reply: "no", note: null, do_not_call: "yes" })).toEqual({ type: "practice_outcome", doNotCall: "yes", reply: { answer: "no", note: null } });
    expect(m({ reply: "sure" })).toBeNull();
    expect(m({ do_not_call: "unsure" })).toEqual({ type: "practice_outcome", doNotCall: "unsure" });
  });
});

describe("an agreement older than a year is asked for again (C1, 2 Dec 2026)", () => {
  it("365 days is fine, 366 is not; a day in the future still is not", () => {
    const today = "2026-12-02";
    expect(agreementProblem({ how: "phone", agreedOn: "2025-12-02", words: null }, today)).toBeNull();
    expect(agreementProblem({ how: "phone", agreedOn: "2025-12-01", words: null }, today)).toBe("incomplete");
    expect(agreementProblem({ how: "phone", agreedOn: "2026-12-03", words: null }, today)).toBe("incomplete");
    expect(agreementProblem({ how: "phone", agreedOn: "2026-11-01", words: null }, today)).toBeNull();
  });
});
