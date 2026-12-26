import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ user: vi.fn(), tenant: vi.fn(), brief: vi.fn(), book: vi.fn(), revalidate: vi.fn(), lang: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => h.user() }));
vi.mock("@/i18n/get-lang", () => ({ getLang: () => h.lang() }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: (...a: unknown[]) => h.tenant(...a) }));
vi.mock("@/lib/api/calls", () => ({ getCallBrief: (...a: unknown[]) => h.brief(...a) }));
vi.mock("@/lib/api/call-book-visit", () => ({ bookVisitFromCall: (...a: unknown[]) => h.book(...a) }));
vi.mock("next/cache", () => ({ revalidatePath: (...a: unknown[]) => h.revalidate(...a) }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`redirect:${to}`); } }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { visit } from "@/lib/api/visits-fixtures";

import { bookVisitFromCallAction } from "./book-visit-actions";

/** "Book this visit" (C1, 22 Dec 2026): one press books the visit the caller asked for and saves the caller as a customer; nothing is sent. */
const T = "66666666-6666-4666-8666-666666666666";
const C = "33333333-3333-4333-8333-333333333333";
const L = "22222222-2222-4222-8222-222222222222";
const K = "44444444-4444-4444-8444-444444444444";
const input = { callId: C, date: "2026-12-27", slot: "11:00", name: "" };
const booked = (over: Partial<ReturnType<typeof visit>> = {}, replayed = false) => ({ visit: visit({ date: "2026-12-27", starts_at: "2026-12-27T05:30:00Z", contact_name: null, ...over }), leadId: L, contactId: K, replayed });
const refusal = (status: number, code: string) => new ApiRequestError(status, code, "server words");

beforeEach(() => {
  h.lang.mockReset().mockResolvedValue("en");
  h.user.mockReset().mockResolvedValue({ accessToken: "tok" });
  h.tenant.mockReset().mockResolvedValue({ role: "owner" });
  h.brief.mockReset().mockResolvedValue({ leadId: null, gist: null, visitAt: null });
  h.book.mockReset().mockResolvedValue(booked());
  h.revalidate.mockReset();
});

describe("Book this visit: the happy path", () => {
  it("books with the day, the slot and the typed name, says the day and time, and reads the calls, Today and Visits again", async () => {
    const r = await bookVisitFromCallAction(T, { ...input, name: "  Ravi " });
    expect(h.book).toHaveBeenCalledWith("tok", T, C, { date: "2026-12-27", slot: "11:00", name: "Ravi" });
    expect(r).toEqual({ ok: true, message: "Visit booked: Sun, 27 Dec, 11 am", existing: null });
    expect(h.revalidate.mock.calls.map((c) => c[0])).toEqual([`/app/tenants/${T}/calls`, `/app/tenants/${T}`, `/app/tenants/${T}/visits`]);
  });
  it("no name typed: none is sent (the API keeps the call's name, else 'Caller ending 123')", async () => {
    await bookVisitFromCallAction(T, input);
    expect(h.book).toHaveBeenCalledWith("tok", T, C, { date: "2026-12-27", slot: "11:00", name: null });
  });
  it("a second press replays: the same visit, said as already booked", async () => {
    h.book.mockResolvedValue(booked({}, true));
    expect(await bookVisitFromCallAction(T, input)).toEqual({ ok: true, message: "This visit was already booked: Sun, 27 Dec, 11 am", existing: null });
  });
  it.each(["admin", "sales"])("%s may book", async (role) => {
    h.tenant.mockResolvedValue({ role });
    expect((await bookVisitFromCallAction(T, input)).ok).toBe(true);
  });
});

describe("a number that is already a customer keeps the saved name", () => {
  it("the typed name differs from the saved one: 'Already a customer: <name>'", async () => {
    h.book.mockResolvedValue(booked({ contact_name: "Lakshmi Devi" }));
    expect(await bookVisitFromCallAction(T, { ...input, name: "Laxmi" })).toMatchObject({ ok: true, existing: "Already a customer: Lakshmi Devi" });
  });
  it("the call already had a customer: said even without a typed name", async () => {
    h.brief.mockResolvedValue({ leadId: L, gist: null, visitAt: null });
    h.book.mockResolvedValue(booked({ contact_name: "Lakshmi Devi" }));
    expect(await bookVisitFromCallAction(T, input)).toMatchObject({ existing: "Already a customer: Lakshmi Devi" });
  });
  it("a new customer saved with the typed name, or the 'Caller ending' placeholder, is never called an existing customer", async () => {
    h.book.mockResolvedValue(booked({ contact_name: "Ravi" }));
    expect(await bookVisitFromCallAction(T, { ...input, name: "ravi" })).toMatchObject({ existing: null });
    h.brief.mockResolvedValue({ leadId: L, gist: null, visitAt: null });
    h.book.mockResolvedValue(booked({ contact_name: "Caller ending 123" }));
    expect(await bookVisitFromCallAction(T, input)).toMatchObject({ existing: null });
  });
  it("the API's contact_existed true says it, even when the web would not have guessed it", async () => {
    h.book.mockResolvedValue({ ...booked({ contact_name: "Lakshmi Devi" }), contactExisted: true });
    expect(await bookVisitFromCallAction(T, input)).toMatchObject({ existing: "Already a customer: Lakshmi Devi" });
    h.book.mockResolvedValue({ ...booked({ contact_name: "Caller ending 123" }), contactExisted: true });
    expect(await bookVisitFromCallAction(T, input)).toMatchObject({ existing: null }); // the placeholder is never told as a name
  });
  it("contact_existed false says nothing, even where the web's inference would have said 'Already a customer'", async () => {
    h.brief.mockResolvedValue({ leadId: L, gist: null, visitAt: null });
    h.book.mockResolvedValue({ ...booked({ contact_name: "Lakshmi Devi" }), contactExisted: false });
    expect(await bookVisitFromCallAction(T, { ...input, name: "Laxmi" })).toMatchObject({ ok: true, existing: null });
  });
  it("contact_existed null (unreadable) keeps the web's inference", async () => {
    h.brief.mockResolvedValue({ leadId: L, gist: null, visitAt: null });
    h.book.mockResolvedValue({ ...booked({ contact_name: "Lakshmi Devi" }), contactExisted: null });
    expect(await bookVisitFromCallAction(T, input)).toMatchObject({ existing: "Already a customer: Lakshmi Devi" });
  });
  it("the call read failing changes nothing: the booking still goes", async () => {
    h.brief.mockRejectedValue(new Error("down"));
    expect((await bookVisitFromCallAction(T, input)).ok).toBe(true);
  });
});

describe("refusals: one plain sentence for each code", () => {
  it.each([
    [409, "test_call", "This was a test call, so there is no visit to book.", false],
    [409, "no_number", "The caller's number was not kept. Book the visit in Visits.", false],
    [409, "do_not_call", "This number is on your do-not-contact list, so the visit cannot be booked here.", false],
    [409, "already_booked", "A visit is already booked from this call.", true],
    [409, "visit_cancelled", "This visit was cancelled. Book again in Visits.", true],
    [409, "call_state", "This call is still going on. Book the visit after it ends.", true],
    [409, "slot_full", "Every place at that time is taken. Choose another time.", true],
    [409, "shop_closed", "Closed that day. Choose another day.", false],
    [409, "date_past", "That date has already passed.", false],
    [404, "not_found", "Booking from a call is not available yet.", false],
    [405, "method_not_allowed", "Booking from a call is not available yet.", false],
    [403, "forbidden", "Your role does not allow this. Nothing was changed.", false],
  ])("%s %s", async (status, code, sentence, stale) => {
    h.book.mockRejectedValue(refusal(status, code));
    const r = await bookVisitFromCallAction(T, input);
    expect(r).toEqual({ ok: false, error: sentence, ...(stale ? { stale: true } : {}) });
    expect(h.revalidate).not.toHaveBeenCalled();
  });
  it.each([["slot_invalid"], ["visit_state"], ["customer_erased"]])("%s uses the visits' own sentence", async (code) => {
    h.book.mockRejectedValue(refusal(409, code));
    const r = await bookVisitFromCallAction(T, input);
    expect(r.ok).toBe(false);
    expect(r.ok ? "" : r.error).not.toMatch(/server words|That did not work/);
  });
  it("a server failure is the general sentence; never the server's text", async () => {
    h.book.mockRejectedValue(refusal(500, "internal"));
    expect(await bookVisitFromCallAction(T, input)).toEqual({ ok: false, error: "That did not work. Nothing was changed. Try again." });
  });
  it("a Viewer is refused before anything is asked", async () => {
    h.tenant.mockResolvedValue({ role: "viewer" });
    expect(await bookVisitFromCallAction(T, input)).toEqual({ ok: false, error: "Your role does not allow this. Nothing was changed." });
    expect(h.book).not.toHaveBeenCalled();
  });
  it("a bad id, day, slot or a long name is refused without a request", async () => {
    for (const bad of [{ ...input, callId: "../x" }, { ...input, date: "2026-02-30" }, { ...input, slot: "11:5" }, { ...input, name: "x".repeat(121) }]) {
      expect((await bookVisitFromCallAction(T, bad)).ok).toBe(false);
    }
    expect((await bookVisitFromCallAction("nope", input)).ok).toBe(false);
    expect(h.book).not.toHaveBeenCalled();
  });
  it("a rejected session goes to sign-in", async () => {
    h.book.mockRejectedValue(new ApiAuthError());
    await expect(bookVisitFromCallAction(T, input)).rejects.toThrow("redirect:/login");
  });
});

describe("the WhatsApp confirmation (25 Dec 2026)", () => {
  it("goes along only when the box was on the screen, and is said only when it was ticked", async () => {
    expect(await bookVisitFromCallAction(T, { ...input, sendConfirmation: true })).toMatchObject({ ok: true, message: "Visit booked: Sun, 27 Dec, 11 am. The confirmation goes to the customer on WhatsApp." });
    expect(h.book).toHaveBeenLastCalledWith("tok", T, C, { date: "2026-12-27", slot: "11:00", name: null, sendConfirmation: true });
    expect(await bookVisitFromCallAction(T, { ...input, sendConfirmation: false })).toMatchObject({ ok: true, message: "Visit booked: Sun, 27 Dec, 11 am" });
  });
});
