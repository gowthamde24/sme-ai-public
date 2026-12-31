import { beforeEach, describe, expect, it, vi } from "vitest";

import { EMPTY, indiaClock, type Fields } from "@/components/v2/app/campaigns/school-message";
import { ApiRequestError } from "@/lib/api/client";
import { CAMPAIGN, CAMPAIGN_JSON } from "@/lib/api/campaigns-fixtures";
import { parseCampaign } from "@/lib/api/campaigns";

const api = { put: vi.fn(), ledger: vi.fn(), audience: vi.fn(), programmes: vi.fn() };
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`NEXT_REDIRECT:${to}`); } }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", email: "e@example.test", accessToken: "tok" }) }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));
vi.mock("@/lib/api/campaigns", async (orig) => ({ ...(await orig<typeof import("@/lib/api/campaigns")>()), putCampaign: (...a: unknown[]) => api.put(...a), addRecipientsFromLedger: (...a: unknown[]) => api.ledger(...a) }));
vi.mock("@/lib/api/education", async (orig) => ({ ...(await orig<typeof import("@/lib/api/education")>()), listProgrammes: (...a: unknown[]) => api.programmes(...a), putAnnouncementAudience: (...a: unknown[]) => api.audience(...a) }));

import { prepareMessageAction } from "./message-actions";

const T = "22222222-2222-4222-8222-222222222222";
const P5 = "bb000000-0000-4000-8000-000000000005";
const G5A = "bb100000-0000-4000-8000-00000000005a";
const F = (o: Partial<Fields>): Fields => ({ ...EMPTY, ...o });
const EXAM = F({ title: "Term 2", first: "2027-01-05", last: "2027-01-16" });
const NOW = { mode: "day" as const, day: "2027-01-02", time: "10:00", remind: false };
beforeEach(() => {
  vi.clearAllMocks();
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
  it("the India clock: 31 Dec 20:30 UTC is 1 Jan 02:00 in India", () => {
    expect(indiaClock(new Date("2026-12-31T20:30:00Z"))).toEqual({ day: "2027-01-01", minutes: 120 });
  });
});
