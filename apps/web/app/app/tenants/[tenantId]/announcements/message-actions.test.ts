import { beforeEach, describe, expect, it, vi } from "vitest";

import { EMPTY, indiaClock, type Fields, type When } from "@/components/v2/app/campaigns/school-message";
import { ApiRequestError } from "@/lib/api/client";
import { CAMPAIGN, CAMPAIGN_JSON } from "@/lib/api/campaigns-fixtures";
import { parseCampaign } from "@/lib/api/campaigns";

const api = { put: vi.fn(), ledger: vi.fn(), audience: vi.fn(), programmes: vi.fn(), get: vi.fn(), clear: vi.fn(), state: vi.fn(), approve: vi.fn() };
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`NEXT_REDIRECT:${to}`); } }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", email: "e@example.test", accessToken: "tok" }) }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
vi.mock("@/lib/api/campaigns", async (orig) => ({ ...(await orig<typeof import("@/lib/api/campaigns")>()), putCampaign: (...a: unknown[]) => api.put(...a), addRecipientsFromLedger: (...a: unknown[]) => api.ledger(...a), getCampaign: (...a: unknown[]) => api.get(...a), clearRecipients: (...a: unknown[]) => api.clear(...a), approveCampaign: (...a: unknown[]) => api.approve(...a) }));
vi.mock("../campaigns/actions", () => ({ campaignStateAction: (...a: unknown[]) => api.state(...a) }));
vi.mock("@/lib/api/education", async (orig) => ({ ...(await orig<typeof import("@/lib/api/education")>()), listProgrammes: (...a: unknown[]) => api.programmes(...a), putAnnouncementAudience: (...a: unknown[]) => api.audience(...a) }));

import { approveMessageAction, prepareMessageAction, stopMessageAction } from "./message-actions";

const T = "22222222-2222-4222-8222-222222222222";
const P5 = "bb000000-0000-4000-8000-000000000005";
const G5A = "bb100000-0000-4000-8000-00000000005a";
const F = (o: Partial<Fields>): Fields => ({ ...EMPTY, ...o });
const EXAM = F({ title: "Term 2", first: "2027-01-05", last: "2027-01-16" });
const NOW = { mode: "day" as const, day: "2027-01-02", time: "10:00", remind: false };
beforeEach(() => {
  vi.clearAllMocks();
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-31T06:30:00Z")); // 12:00 in India
  api.get.mockRejectedValue(new ApiRequestError(404, "not_found", "x")); // (a new draft: nothing there yet)
  api.clear.mockResolvedValue(undefined);
  api.state.mockResolvedValue({ ok: true });
  api.approve.mockResolvedValue({ planned_steps: 2, past_steps: 0, sending_on: true });
  vi.stubEnv("SCHOOL_MESSAGES_SCREENS", "1");
  api.put.mockResolvedValue({ campaign: parseCampaign(CAMPAIGN_JSON), created: true, back_to_draft: false });
  api.audience.mockResolvedValue({ added: 31, skipped: [{ row: 1, reason: "no_phone" }, { row: 2, reason: "no_phone" }], recipients: 31 });
  api.ledger.mockResolvedValue({ added: 18, skipped: [] });
  api.programmes.mockResolvedValue([{ id: P5, name: "Class 5", students: 31, groups: [{ id: G5A, label: "A", students: 16 }] }]);
});

describe("Check and send makes the message on the server, from the answers", () => {
  it("an exam for a class: the campaign's name, words (the school's language), steps and audience are made here; the counts come back", async () => {
    const out = await prepareMessageAction(T, CAMPAIGN, { kind: "exam", fields: EXAM, when: NOW, audience: { mode: "class", programmeId: P5, groupId: G5A } });
    expect(out).toEqual({ ok: true, campaignId: CAMPAIGN_JSON.id, added: 31, skipped: 2, className: "Class 5 A" });
    expect(api.put).toHaveBeenCalledWith("tok", T, CAMPAIGN, expect.objectContaining({
      name: "Exam dates, Term 2, Class 5 A", kind: "exam", language: "en", waTemplateId: null, callAfterStep: null,
      messageText: "Hello, Class 5 A: Term 2 exams start on 5 January. The last exam is on 16 January. All the best! – {{business}}",
      steps: [{ offset_days: -3, time: "10:00" }],
    }));
    expect(api.audience).toHaveBeenCalledWith("tok", T, CAMPAIGN_JSON.id, { scope: "group", groupId: G5A, date: "2027-01-05" });
  });
  it("the whole school: scope all; the class's name is read from the school's own list, never taken from the browser", async () => {
    await prepareMessageAction(T, CAMPAIGN, { kind: "exam", fields: EXAM, when: NOW, audience: { mode: "all", programmeId: "", groupId: "" } });
    expect(api.audience).toHaveBeenCalledWith("tok", T, CAMPAIGN_JSON.id, { scope: "all", date: "2027-01-05" });
    expect(api.programmes).not.toHaveBeenCalled();
    const bad = await prepareMessageAction(T, CAMPAIGN, { kind: "exam", fields: EXAM, when: NOW, audience: { mode: "class", programmeId: "bb000000-0000-4000-8000-0000000000ff", groupId: "" } });
    expect(bad.ok).toBe(false);
    expect(api.put).toHaveBeenCalledTimes(1);
  });
  it("a fee reminder: the parents who still owe, each counted from their own due day (no day or class asked)", async () => {
    const out = await prepareMessageAction(T, CAMPAIGN, { kind: "fee_due", fields: EMPTY, when: { mode: "day", day: "", time: "10:00", remind: true }, audience: { mode: "all", programmeId: "", groupId: "" } });
    expect(out).toMatchObject({ ok: true, added: 18, skipped: 0 });
    expect(api.put).toHaveBeenCalledWith("tok", T, CAMPAIGN, expect.objectContaining({ kind: "fee_due", steps: [{ offset_days: -1, time: "09:00" }, { offset_days: 0, time: "10:00" }], messageText: expect.stringContaining("{{amount}}") }));
    expect(api.ledger).toHaveBeenCalledWith("tok", T, CAMPAIGN_JSON.id, expect.objectContaining({ party: "student" }));
    expect(api.audience).not.toHaveBeenCalled();
  });
  it("unanswered questions, an unknown kind or the screens off: nothing is made", async () => {
    expect((await prepareMessageAction(T, CAMPAIGN, { kind: "exam", fields: F({}), when: NOW, audience: { mode: "all", programmeId: "", groupId: "" } })).ok).toBe(false);
    expect((await prepareMessageAction(T, CAMPAIGN, { kind: "offer" as never, fields: EXAM, when: NOW, audience: { mode: "all", programmeId: "", groupId: "" } })).ok).toBe(false);
    vi.stubEnv("SCHOOL_MESSAGES_SCREENS", "");
    expect((await prepareMessageAction(T, CAMPAIGN, { kind: "exam", fields: EXAM, when: NOW, audience: { mode: "all", programmeId: "", groupId: "" } })).ok).toBe(false);
    expect(api.put).not.toHaveBeenCalled();
  });
  it("the information text is the school's own words; a short link is refused before anything is made", async () => {
    expect((await prepareMessageAction(T, CAMPAIGN, { kind: "info", fields: F({ note: "Bring a notebook", link: "https://bit.ly/x" }), when: NOW, audience: { mode: "all", programmeId: "", groupId: "" } })).ok).toBe(false);
    expect(api.put).not.toHaveBeenCalled();
    await prepareMessageAction(T, CAMPAIGN, { kind: "info", fields: F({ note: "Bring a notebook", link: "https://forms.example.org/q7" }), when: { ...NOW, day: "2027-01-02" }, audience: { mode: "all", programmeId: "", groupId: "" } });
    expect(api.put).toHaveBeenCalledWith("tok", T, CAMPAIGN, expect.objectContaining({ messageText: "Hello, Bring a notebook https://forms.example.org/q7 – {{business}}", kind: "info" }));
  });
  it("a refusal of the API is said in our words; a rejected session goes to sign-in", async () => {
    api.put.mockRejectedValueOnce(new ApiRequestError(409, "not_available_yet", "x"));
    const out = await prepareMessageAction(T, CAMPAIGN, { kind: "exam", fields: EXAM, when: NOW, audience: { mode: "all", programmeId: "", groupId: "" } });
    expect(out).toMatchObject({ ok: false, error: expect.stringContaining("not switched on") });
  });
  it("Change makes the SAME draft again: its list is cleared first, so the whole school then Class 5 never leaves both lists in it", async () => {
    api.put.mockResolvedValue({ campaign: parseCampaign(CAMPAIGN_JSON), created: false, back_to_draft: false });
    api.get.mockResolvedValue({ status: "draft", kind: "exam" });
    const order: string[] = [];
    api.clear.mockImplementation(async () => { order.push("clear"); });
    api.put.mockImplementation(async () => { order.push("save"); return { campaign: parseCampaign(CAMPAIGN_JSON), created: false, back_to_draft: false }; });
    api.audience.mockImplementation(async () => { order.push("audience"); return { added: 16, skipped: [], recipients: 16 }; });
    const out = await prepareMessageAction(T, CAMPAIGN, { kind: "exam", fields: EXAM, when: NOW, audience: { mode: "class", programmeId: P5, groupId: G5A } });
    expect(out).toMatchObject({ ok: true, added: 16 });
    expect(order).toEqual(["clear", "save", "audience"]); // (clear FIRST: if it fails nothing else has changed)
    api.put.mockReset();
    api.put.mockResolvedValue({ campaign: parseCampaign(CAMPAIGN_JSON), created: true, back_to_draft: false });
    api.get.mockRejectedValue(new ApiRequestError(404, "not_found", "x"));
    api.clear.mockClear();
    await prepareMessageAction(T, CAMPAIGN, { kind: "exam", fields: EXAM, when: NOW, audience: { mode: "all", programmeId: "", groupId: "" } });
    expect(api.clear).not.toHaveBeenCalled(); // (a new draft has no list to clear)
  });
  it("a message that is already approved, running or of another kind is never changed from here", async () => {
    for (const old of [{ status: "approved", kind: "exam" }, { status: "running", kind: "exam" }, { status: "draft", kind: "event" }]) {
      api.get.mockResolvedValue(old);
      expect((await prepareMessageAction(T, CAMPAIGN, { kind: "exam", fields: EXAM, when: NOW, audience: { mode: "all", programmeId: "", groupId: "" } })).ok).toBe(false);
    }
    expect(api.put).not.toHaveBeenCalled();
    expect(api.clear).not.toHaveBeenCalled();
  });
  it("days that cannot be: an event that was yesterday, 31 February, a day after the event, a day that has gone by: each refused with its own words, nothing made", async () => {
    const ask = (fields: Fields, when: When = NOW) => prepareMessageAction(T, CAMPAIGN, { kind: "event", fields, when, audience: { mode: "all", programmeId: "", groupId: "" } });
    const EV = F({ title: "Annual day", first: "2027-01-10", time: "10:00" });
    expect(await ask(F({ ...EV, first: "2026-12-30" }))).toMatchObject({ ok: false, field: "first", problem: "past" });
    expect(await ask(F({ ...EV, first: "2027-02-31" }))).toMatchObject({ ok: false, field: "first", problem: "day" });
    expect(await ask(EV, { ...NOW, day: "2027-01-11" })).toMatchObject({ ok: false, error: expect.stringContaining("after the day it is about") });
    expect(await ask(EV, { ...NOW, day: "2026-12-31", time: "11:00" })).toMatchObject({ ok: false, error: expect.stringContaining("already gone by") });
    expect(api.put).not.toHaveBeenCalled(); // (every refusal above made nothing)
    expect(await ask(F({ ...EV, first: "2027-01-01", time: "08:00" }), { mode: "now", day: "", time: "", remind: false })).toMatchObject({ ok: true }); // (12:00 now: goes at 12:15 on 31 Dec, before the day)
    vi.setSystemTime(new Date("2026-12-31T15:30:00Z")); // 21:00 in India: "now" waits for 9 am tomorrow, after an 08:00 start
    expect(await ask(F({ ...EV, first: "2027-01-01", time: "08:00" }), { mode: "now", day: "", time: "", remind: false })).toMatchObject({ ok: false, error: expect.stringContaining("after it has started") }); // (the evening before: Messages wait for 9 am)
    expect(await ask(F({ ...EV, title: "Hi {{name}}" }))).toMatchObject({ ok: false, field: "title", problem: "braces" });
    expect(await ask(F({ ...EV, place: "Maths marks hall" }))).toMatchObject({ ok: false, field: "place", problem: "marks" });
  });
  it("a fee reminder lists only the parents whose due day has not gone by (from today, or tomorrow when today's time has passed)", async () => {
    await prepareMessageAction(T, CAMPAIGN, { kind: "fee_due", fields: EMPTY, when: { mode: "day", day: "", time: "10:00", remind: false }, audience: { mode: "all", programmeId: "", groupId: "" } });
    expect(api.ledger).toHaveBeenLastCalledWith("tok", T, CAMPAIGN_JSON.id, { due_from: "2027-01-01", due_to: "2028-01-01", party: "student" }); // 12:00 now: today's 10:00 has gone by, so a parent due today would get nothing: from tomorrow
    vi.setSystemTime(new Date("2026-12-31T02:30:00Z")); // 08:00 in India
    await prepareMessageAction(T, CAMPAIGN, { kind: "fee_due", fields: EMPTY, when: { mode: "day", day: "", time: "10:00", remind: false }, audience: { mode: "all", programmeId: "", groupId: "" } });
    expect(api.ledger).toHaveBeenLastCalledWith("tok", T, CAMPAIGN_JSON.id, { due_from: "2026-12-31", due_to: "2027-12-31", party: "student" });
  });
  it("approval looks at the saved audience on the SERVER too: a class that is gone, nothing saved or an unknown scope is refused and nothing is approved", async () => {
    const SHA = "a".repeat(64);
    const draft = (filter: unknown, kind = "exam") => api.get.mockResolvedValue({ status: "draft", kind, audience_filter: filter });
    draft({ scope: "programme", programme_id: "bb000000-0000-4000-8000-0000000000ee" });
    expect(await approveMessageAction(T, CAMPAIGN, SHA)).toMatchObject({ ok: false, error: expect.stringContaining("The class can't be shown") });
    draft(null);
    expect((await approveMessageAction(T, CAMPAIGN, SHA)).ok).toBe(false);
    draft({ scope: "everyone" });
    expect((await approveMessageAction(T, CAMPAIGN, SHA)).ok).toBe(false);
    expect(api.approve).not.toHaveBeenCalled();
  });
  it("approval of a message whose audience can be shown goes on to the campaign approval with the hash the Owner saw; a fee reminder has no class to check; an approved one or the screens off are refused", async () => {
    const SHA = "b".repeat(64);
    api.get.mockResolvedValue({ status: "draft", kind: "exam", audience_filter: { scope: "group", group_id: G5A, date: "2027-01-05" } });
    expect(await approveMessageAction(T, CAMPAIGN, SHA)).toMatchObject({ ok: true, planned: 2 });
    expect(api.approve).toHaveBeenLastCalledWith("tok", T, CAMPAIGN, SHA);
    api.get.mockResolvedValue({ status: "draft", kind: "exam", audience_filter: { scope: "all", date: "2027-01-05" } });
    expect((await approveMessageAction(T, CAMPAIGN, SHA)).ok).toBe(true);
    api.get.mockResolvedValue({ status: "draft", kind: "fee_due", audience_filter: { due_from: "2027-01-01", due_to: "2028-01-01" } });
    expect((await approveMessageAction(T, CAMPAIGN, SHA)).ok).toBe(true);
    api.approve.mockClear();
    api.get.mockResolvedValue({ status: "approved", kind: "exam", audience_filter: { scope: "all" } });
    expect((await approveMessageAction(T, CAMPAIGN, SHA)).ok).toBe(false);
    api.get.mockResolvedValue({ status: "draft", kind: "offer", audience_filter: { scope: "all" } });
    expect((await approveMessageAction(T, CAMPAIGN, SHA)).ok).toBe(false);
    vi.stubEnv("SCHOOL_MESSAGES_SCREENS", "");
    api.get.mockResolvedValue({ status: "draft", kind: "exam", audience_filter: { scope: "all" } });
    expect((await approveMessageAction(T, CAMPAIGN, SHA)).ok).toBe(false);
    expect(api.approve).not.toHaveBeenCalled();
  });
  it("a class list that cannot be read says 'try again' (not 'choose it again'); an ended session goes to sign-in; the screens' own approval does not need the old campaign page", async () => {
    api.get.mockResolvedValue({ status: "draft", kind: "exam", audience_filter: { scope: "programme", programme_id: P5 } });
    api.programmes.mockRejectedValueOnce(new Error("down"));
    expect(await approveMessageAction(T, CAMPAIGN, "c".repeat(64))).toMatchObject({ ok: false, error: expect.stringContaining("Please try again") });
    api.programmes.mockRejectedValueOnce(new (await import("@/lib/api/client")).ApiAuthError("expired"));
    await expect(approveMessageAction(T, CAMPAIGN, "c".repeat(64))).rejects.toThrow("NEXT_REDIRECT:/login");
    expect(api.approve).not.toHaveBeenCalled();
  });
  it("Stop this message cancels the campaign, nothing else", async () => {
    expect(await stopMessageAction(T, CAMPAIGN)).toEqual({ ok: true });
    expect(api.state).toHaveBeenCalledWith(T, CAMPAIGN, "cancel");
    api.state.mockResolvedValueOnce({ ok: false, error: "Not allowed." });
    expect(await stopMessageAction(T, CAMPAIGN)).toEqual({ ok: false, error: "Not allowed." });
  });
  it("the India clock: 31 Dec 20:30 UTC is 1 Jan 02:00 in India", () => {
    expect(indiaClock(new Date("2026-12-31T20:30:00Z"))).toEqual({ day: "2027-01-01", minutes: 120 });
  });
});
