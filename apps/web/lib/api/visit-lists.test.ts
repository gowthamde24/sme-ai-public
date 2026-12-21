import { afterEach, describe, expect, it, vi } from "vitest";

const request = vi.hoisted(() => vi.fn());
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: request }));

import { ApiRequestError } from "./client";
import { addVisitList, readVisitSettings, visitErrorOf } from "./visit-lists";

afterEach(() => request.mockReset());
const T = "22222222-2222-4222-8222-222222222222";
const L = "33333333-3333-4333-8333-333333333333";
const SETTINGS = { statement: "These people visited or spoke to us and agreed to a call.", statement_language: "en", statement_version: "2026-12-21", max_people: 200, days: 7 };

describe("the visit list routes", () => {
  it("settings are asked in the person's language; a 404 is 'switched off', any other failure is not", async () => {
    request.mockResolvedValueOnce(SETTINGS);
    expect(await readVisitSettings("tok", T, "te")).toEqual({ statement: SETTINGS.statement, statementLanguage: "en", statementVersion: "2026-12-21", maxPeople: 200, days: 7 });
    expect(request.mock.calls[0][0]).toBe(`/v1/tenants/${T}/visit-lists/settings?language=te`);
    request.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    expect(await readVisitSettings("tok", T, "en")).toBeNull();
    request.mockRejectedValueOnce(new ApiRequestError(500, "x", "x"));
    await expect(readVisitSettings("tok", T, "en")).rejects.toBeInstanceOf(ApiRequestError);
  });
  it("the list goes with the version and the language of the sentence that was shown", async () => {
    request.mockResolvedValueOnce({ list_id: L, added: 1, left_out: [{ row: 1, reason: "do_not_call" }, { row: -1, reason: "x" }], call_until: "2026-12-27" });
    const out = await addVisitList("tok", T, { listId: L, statementVersion: "2026-12-21", statementLanguage: "en", people: [{ name: "Meena", phone: "9848022338", visitedOn: "2026-12-20", askedAbout: "silk saree" }] });
    expect(out).toEqual({ listId: L, added: 1, leftOut: [{ row: 1, reason: "do_not_call" }], callUntil: "2026-12-27" });
    expect(JSON.parse(request.mock.calls[0][2].body)).toEqual({ list_id: L, confirmed: true, statement_version: "2026-12-21", statement_language: "en", people: [{ name: "Meena", phone: "9848022338", visited_on: "2026-12-20", asked_about: "silk saree" }] });
  });
  it("refusals become closed words", () => {
    const e = (s: number, c: string) => visitErrorOf(new ApiRequestError(s, c, "x"));
    expect([e(422, "consent_required"), e(409, "statement_changed"), e(403, "workspace_read_only"), e(403, "forbidden"), e(404, "not_found"), e(422, "validation"), e(503, "x"), visitErrorOf(new Error("x"))]).toEqual(["consent", "changed", "read_only", "forbidden", "not_available", "invalid", "down", "down"]);
  });
});
