import { beforeEach, describe, expect, it, vi } from "vitest";

const ask = vi.hoisted(() => vi.fn());
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: ask }));

import { ApiAuthError, ApiRequestError } from "./client";
import { parseResults, readEmployeeResults } from "./employee-results";

const T = "11111111-1111-4111-8111-111111111111";
const E = "22222222-2222-4222-8222-222222222222";
const day = (over: Record<string, unknown> = {}) => ({ calls_answered: 12, visits_booked: 3, call_backs: 2, not_answered: 1, average_seconds: 80, ...over });
const wire = (over: Record<string, unknown> = {}) => ({ employees: [{ employee_id: E, is_default: true, today: day({ calls_answered: 0, average_seconds: null }), days_7: day(over), days_30: day() }] });
const refused = (status: number) => new ApiRequestError(status, "x", "x");

beforeEach(() => ask.mockReset());

describe("what each employee's calls came to", () => {
  it("is read by the employee's id, and what is not known stays null", () => {
    const r = parseResults(wire({ not_answered: null }))[E];
    expect(r.days_7).toEqual({ callsAnswered: 12, visitsBooked: 3, callBacks: 2, notAnswered: null, averageSeconds: 80 });
    expect(r.today).toMatchObject({ callsAnswered: 0, averageSeconds: null });
  });
  it("leaves out a row that is not the contract's shape, never a made-up 0", () => {
    const log = vi.spyOn(console, "error").mockImplementation(() => undefined);
    expect(parseResults(wire({ visits_booked: undefined }))).toEqual({});
    expect(parseResults(wire({ calls_answered: -1 }))).toEqual({});
    log.mockRestore();
  });
  it("asks for this business", async () => {
    ask.mockResolvedValue(wire());
    expect(Object.keys((await readEmployeeResults("tok", T)) as object)).toEqual([E]);
    expect(ask).toHaveBeenCalledWith(`/v1/tenants/${T}/employees/results`, "tok");
  });
  it("an API without it is null, a failed read is 'unread', a lost session is passed on", async () => {
    for (const status of [404, 422]) {
      ask.mockRejectedValueOnce(refused(status));
      expect(await readEmployeeResults("tok", T)).toBeNull();
    }
    for (const error of [refused(500), refused(403), new Error("network")]) {
      ask.mockRejectedValueOnce(error);
      expect(await readEmployeeResults("tok", T)).toBe("unread");
    }
    const lost = Object.create(ApiAuthError.prototype) as ApiAuthError;
    ask.mockRejectedValueOnce(lost);
    await expect(readEmployeeResults("tok", T)).rejects.toBe(lost);
  });
});
