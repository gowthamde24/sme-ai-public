import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ ask: vi.fn() }));
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: api.ask }));

import { ApiAuthError, ApiRequestError } from "./client";
import { createCopy, getCopyStart, parseLines, readAnsweredLines, setAnsweredBy, updateCopy } from "./employee-copy";
import { parseEmployees } from "./employees";

const T = "11111111-1111-4111-8111-111111111111";
const E = "22222222-2222-4222-8222-222222222222";
const L = "33333333-3333-4333-8333-333333333333";
const emp = (id = E) => ({ id, name: "Arjun", role_code: "custom", status: "on", is_default: false });
const input = { name: "Arjun", gender: "male", voiceId: null, job: "", neverSay: ["free"], rules: ["prices"] } as const;
afterEach(() => vi.resetAllMocks());

describe("a copy of the main assistant (contract employees.md)", () => {
  it("404 = the API does not have it; anything else is not swallowed", async () => {
    api.ask.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    expect(await getCopyStart("t", T)).toBeNull();
    api.ask.mockRejectedValueOnce(new ApiRequestError(503, "unavailable", "x"));
    await expect(getCopyStart("t", T)).rejects.toBeInstanceOf(ApiRequestError);
  });
  it("Create sends the id and never a phone number; the change sends all of it without the id", async () => {
    api.ask.mockResolvedValue(emp());
    await createCopy("t", T, E, input);
    expect(api.ask.mock.calls[0][0]).toBe(`/v1/tenants/${T}/employees/copy`);
    expect(JSON.parse(api.ask.mock.calls[0][2].body)).toEqual({ id: E, name: "Arjun", gender: "male", never_say: ["free"], rules: ["prices"] });
    await updateCopy("t", T, E, input);
    expect(api.ask.mock.calls[1][0]).toBe(`/v1/tenants/${T}/employees/${E}/copy`);
    expect(JSON.parse(api.ask.mock.calls[1][2].body)).not.toHaveProperty("id");
  });
  it("who answers a number: null is sent as null, and the list is what the API answers", async () => {
    api.ask.mockResolvedValue({ lines: [{ id: L, number: "+919000000001", employee_id: null, answering: false }], calls_at_once: 2 });
    expect(await setAnsweredBy("t", T, L, null)).toEqual({ lines: [{ id: L, display: "+91 90000 00001", employeeId: null, answering: false }], callsAtOnce: 2 });
    expect(JSON.parse(api.ask.mock.calls[0][2].body)).toEqual({ employee_id: null });
  });
  it("whether calls are on is read when the API says it, and is unknown (not off) when it does not", () => {
    const one = (calls_on?: unknown) => parseLines({ lines: [{ id: L, number: "+919000000001", employee_id: null, answering: false, calls_on }], calls_at_once: 1 }).lines[0].callsOn;
    expect([one(true), one(false), one(), one("no")]).toEqual([true, false, undefined, undefined]);
  });
  it("a list that cannot be read is null, a lost session is not", async () => {
    api.ask.mockRejectedValueOnce(new Error("down"));
    expect(await readAnsweredLines("t", T)).toBeNull();
    api.ask.mockRejectedValueOnce(new ApiAuthError());
    await expect(readAnsweredLines("t", T)).rejects.toBeInstanceOf(ApiAuthError);
  });
  it("more than 20 employees and numbers are read", () => {
    const id = (i: number) => `44444444-4444-4444-8444-4444444444${String(i).padStart(2, "0")}`;
    const n = Array.from({ length: 45 }, (_, i) => i);
    expect(parseEmployees({ employees: n.map((i) => emp(id(i))), limit: 1 }).employees).toHaveLength(45);
    expect(parseLines({ lines: n.map((i) => ({ id: id(i), number: `+9190000000${String(i).padStart(2, "0")}`, employee_id: null, answering: false })), calls_at_once: 1 }).lines).toHaveLength(45);
  });
});
