import { afterEach, describe, expect, it, vi } from "vitest";

import { LEAD_A, visitJson } from "./visits-fixtures";
import { bookFromCallBody, bookVisitFromCall, parseBookFromCall } from "./call-book-visit";
import { getCall, getCallBrief, listCalls } from "./calls";

/** "Book this visit" (C1, 22 Dec 2026): POST /calls/{id}/book-visit and the `visit_asked` field of the call reads. */
const T = "11111111-1111-4111-8111-111111111111";
const C = "33333333-3333-4333-8333-333333333333";
const K = "44444444-4444-4444-8444-444444444444";
afterEach(() => vi.unstubAllGlobals());
const stub = (body: unknown, status = 200) => {
  const f = vi.fn(async () => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } }));
  vi.stubGlobal("fetch", f);
  return f;
};
const ROW = { id: C, direction: "inbound", state: "completed", live: false, who: "Lakshmi", name: "Lakshmi", purpose: "inbound", language: "te", created_at: "2026-12-22T05:00:00Z", answered_at: null, ended_at: null, elapsed_s: 60, duration_s: 60, outcome: "positive", category: "visit_asked", summary_short: null, refuse_reason: null, lead_id: null, sandbox: false, simulated: false, cost_paise: 0 };
const ASKED = { at: "2026-12-27T05:30:00Z", day_text: "Saturday", time_text: "11", bookable: true, reason: null };

describe("the call reads carry visit_asked", () => {
  it("the list and the detail read it with the name to prefill", async () => {
    stub({ items: [{ ...ROW, visit_asked: ASKED }], next_cursor: null, poll_after_s: 5 });
    const [row] = (await listCalls("tok", T)).items;
    expect(row.visitAsked).toEqual({ at: ASKED.at, dayText: "Saturday", timeText: "11", bookable: true, reason: null });
    expect(row.name).toBe("Lakshmi");
    stub({ ...ROW, name: null, captured: { name: "Ravi" }, visit_asked: { ...ASKED, at: null, bookable: false, reason: "test_call" } });
    const call = await getCall("tok", T, C);
    expect(call.visitAsked).toMatchObject({ at: null, bookable: false, reason: "test_call" });
    expect(call.name).toBe("Ravi");
  });
  it("an older API (no visit_asked) leaves both fields out; null = no visit asked", async () => {
    stub({ items: [ROW, { ...ROW, id: K, visit_asked: null }], next_cursor: null, poll_after_s: 5 });
    const [old, none] = (await listCalls("tok", T)).items;
    expect("visitAsked" in old).toBe(false);
    expect("name" in old).toBe(false);
    expect(none.visitAsked).toBeNull();
  });
  it("Today's brief of a call reads it too (and leaves it out for an older API)", async () => {
    stub({ id: C, lead_id: null, summary_short: null, name: null, captured: { name: "Ravi" }, visit_asked: ASKED });
    expect(await getCallBrief("tok", T, C)).toMatchObject({ visitAsked: { bookable: true, at: ASKED.at }, name: "Ravi" });
    stub({ id: C, lead_id: null, summary_short: null });
    expect(await getCallBrief("tok", T, C)).toEqual({ leadId: null, gist: null, visitAt: null });
  });
});

describe("POST /calls/{id}/book-visit", () => {
  it("sends the day, the slot and a typed name only", async () => {
    expect(bookFromCallBody({ date: "2026-12-27", slot: "11:00", name: "  Ravi   Kumar " })).toEqual({ date: "2026-12-27", slot_start: "11:00", name: "Ravi Kumar" });
    expect(bookFromCallBody({ date: "2026-12-27", slot: "11:00", name: "   " })).toEqual({ date: "2026-12-27", slot_start: "11:00" });
    expect(() => bookFromCallBody({ date: "27-12-2026", slot: "11:00", name: null })).toThrow();
    expect(() => bookFromCallBody({ date: "2026-12-27", slot: "25:00", name: null })).toThrow();
  });
  it("posts to the call's own address and reads the visit, the lead, the contact and replayed", async () => {
    const f = stub({ visit: visitJson({ lead_id: LEAD_A }), lead_id: LEAD_A, contact_id: K, replayed: true });
    const out = await bookVisitFromCall("tok", T, C, { date: "2026-12-27", slot: "11:00", name: null });
    const [url, init] = (f.mock.calls as unknown as [string, RequestInit][])[0];
    expect(String(url)).toMatch(new RegExp(`/v1/tenants/${T}/calls/${C}/book-visit$`));
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({ date: "2026-12-27", slot_start: "11:00" });
    expect(out).toMatchObject({ leadId: LEAD_A, contactId: K, replayed: true });
    expect(out.visit.lead_id).toBe(LEAD_A);
  });
  it("contact_existed (C1 #1709): true / false as sent, null or another type = null, missing (an older API) = left out", () => {
    const base = { visit: visitJson(), lead_id: LEAD_A, contact_id: K, replayed: false };
    expect(parseBookFromCall({ ...base, contact_existed: true }).contactExisted).toBe(true);
    expect(parseBookFromCall({ ...base, contact_existed: false }).contactExisted).toBe(false);
    expect(parseBookFromCall({ ...base, contact_existed: null }).contactExisted).toBeNull();
    expect(parseBookFromCall({ ...base, contact_existed: "yes" }).contactExisted).toBeNull();
    expect("contactExisted" in parseBookFromCall(base)).toBe(false);
  });
  it("refuses a body that breaks the contract, and never posts for a bad id", async () => {
    expect(() => parseBookFromCall({ visit: visitJson(), lead_id: "x", contact_id: K, replayed: false })).toThrow();
    expect(() => parseBookFromCall(null)).toThrow();
    const f = stub({});
    await expect(bookVisitFromCall("tok", T, "../x", { date: "2026-12-27", slot: "11:00", name: null })).rejects.toThrow();
    expect(f).not.toHaveBeenCalled();
  });
});
