import { beforeEach, describe, expect, it, vi } from "vitest";

const apiRequest = vi.fn();
vi.mock("./client", async (importOriginal) => ({ ...(await importOriginal<typeof import("./client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { bookFromCallBody } from "./call-book-visit";
import { ApiRequestError } from "./client";
import { SETTINGS_JSON } from "./scheduler-fixtures";
import { parseSchedulerSettings, putSchedulerSettings } from "./scheduler";
import { getVisitConfirmation, visitConfirmationsOn } from "./visit-confirmation";

const T = "22222222-2222-4222-8222-222222222222";
const L = "c5c78ed6-e536-46af-a5c3-872bb2d844a2";
const refusal = (status: number) => new ApiRequestError(status, "x", "x");
beforeEach(() => void apiRequest.mockReset());

describe("GET /visits/confirmation", () => {
  it("asks for the one customer, call or visit", async () => {
    apiRequest.mockResolvedValue({ will_send: true, reason: null, ticked: true, when: "morning" });
    expect(await getVisitConfirmation("tok", T, { callId: L })).toEqual({ willSend: true, reason: null, ticked: true, when: "morning" });
    expect(apiRequest).toHaveBeenCalledWith(`/v1/tenants/${T}/visits/confirmation?call_id=${L}`, "tok");
  });
  it("404 = switched off: null; another failure is a failure; a reason without a sentence is none", async () => {
    apiRequest.mockRejectedValueOnce(refusal(404)).mockRejectedValueOnce(refusal(503)).mockResolvedValueOnce({ will_send: false, reason: "too_late", ticked: true, when: null });
    expect(await getVisitConfirmation("tok", T, { leadId: L })).toBeNull();
    await expect(getVisitConfirmation("tok", T, { leadId: L })).rejects.toThrow();
    expect(await getVisitConfirmation("tok", T, { visitId: L })).toMatchObject({ willSend: false, reason: null });
  });
  it("on = the route is there and wants an id; everything else reads as off", async () => {
    apiRequest.mockRejectedValueOnce(refusal(422)).mockRejectedValueOnce(refusal(404)).mockRejectedValueOnce(new Error("down"));
    expect([await visitConfirmationsOn("tok", T), await visitConfirmationsOn("tok", T), await visitConfirmationsOn("tok", T)]).toEqual([true, false, false]);
  });
});

describe("the fields go along only when the screen had them", () => {
  it("the setting", async () => {
    expect(parseSchedulerSettings(SETTINGS_JSON)).not.toHaveProperty("visit_confirmation_enabled");
    const on = { ...SETTINGS_JSON, visit_confirmation_enabled: true, visit_confirmation_blocked_by: "whatsapp_not_connected" };
    const s = parseSchedulerSettings(on);
    expect(s).toMatchObject({ visit_confirmation_enabled: true, visit_confirmation_blocked_by: "whatsapp_not_connected" });
    apiRequest.mockResolvedValue(on);
    await putSchedulerSettings("tok", T, s);
    const body = JSON.parse(apiRequest.mock.calls[0][2].body);
    expect(body.visit_confirmation_enabled).toBe(true);
    expect(body).not.toHaveProperty("visit_confirmation_blocked_by");
  });
  it("Book this visit", () => {
    expect(bookFromCallBody({ date: "2026-12-27", slot: "11:00", name: null })).toEqual({ date: "2026-12-27", slot_start: "11:00" });
    expect(bookFromCallBody({ date: "2026-12-27", slot: "11:00", name: null, sendConfirmation: false })).toEqual({ date: "2026-12-27", slot_start: "11:00", send_confirmation: false });
  });
});
