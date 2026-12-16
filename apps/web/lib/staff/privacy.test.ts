import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u1", accessToken: "tok" }) }));

import { ApiContractError } from "@/lib/api/client";

import { openGrievance, parseGrievance, parseGrievancePage, parseGrievanceStep, parsePrivacyQueue, parseRemoved, readGrievance, readGrievances, readPrivacyQueue, recordGrievanceStep, removeFromWaitlist, sampleGrievancesJson, samplePrivacyQueueJson } from "./privacy";
import { daysText, daysTone, nextSteps } from "./privacy-words";

const ID = "7d0c1a2b-0000-4000-8000-000000000001";
const ROW = { id: ID, reference: "GR-2026-000012", kind: "erasure", status: "received", language: "te", received_at: "2026-11-14T06:00:00Z", due_at: "2026-12-14T06:00:00Z", days_left: -2, overdue: true };
const keep = { ...process.env };
beforeEach(() => {
  process.env.STAFF_CONSOLE = "mock";
});
afterEach(() => {
  process.env = { ...keep };
});

describe("the privacy answers (C1's admin-privacy-requests.md)", () => {
  it("reads a page of requests, a request with its history, the answer of Show contact, a step and the queues", () => {
    expect(parseGrievancePage({ items: [ROW], next_cursor: "abc" })).toEqual({ items: [{ id: ID, reference: "GR-2026-000012", kind: "erasure", status: "received", language: "te", receivedAt: ROW.received_at, dueAt: ROW.due_at, daysLeft: -2, overdue: true }], nextCursor: "abc" });
    const d = parseGrievance({ ...ROW, name: "R••• K••••", contact: "r•••@example.test", details: "Delete me", closed_at: null, resolution_note: null, events: [{ at: "2026-12-16T06:00:00Z", kind: "opened", note: null }] });
    expect(d).toMatchObject({ name: "R••• K••••", contact: "r•••@example.test", events: [{ kind: "opened", note: null }] });
    expect(parseGrievance({ ...ROW, name: "Ravi Kumar", contact: "ravi@example.test", details: "Delete me" }, false).events).toEqual([]);
    expect(parseGrievanceStep({ id: ID, reference: "GR-2026-000012", status: "resolved", due_at: ROW.due_at, days_left: 5, closed_at: "2026-12-16T06:00:00Z", changed: true })).toMatchObject({ status: "resolved", changed: true, daysLeft: 5 });
    const q = parsePrivacyQueue(samplePrivacyQueueJson(Date.parse("2026-12-16T06:00:00Z")));
    expect(q.deletions[0]).toMatchObject({ kind: "account", status: "scheduled", daysLeft: 5, tenantId: null });
    expect(q.counts.grievances_overdue).toBe(1);
    expect(parseRemoved({ removed: 0 })).toEqual({ removed: 0 });
  });
  it("refuses any other shape (an unknown kind or status, a missing clock, a request without its history)", () => {
    for (const broken of [{ ...ROW, kind: "delete" }, { ...ROW, status: "closed" }, { ...ROW, days_left: "2" }, { ...ROW, id: "GR-1" }, { ...ROW, received_at: "yesterday" }]) expect(() => parseGrievancePage({ items: [broken], next_cursor: null })).toThrow(ApiContractError);
    expect(() => parseGrievancePage({ next_cursor: null })).toThrow(ApiContractError);
    expect(() => parseGrievance({ ...ROW, name: "x", contact: "y", details: "z" })).toThrow(ApiContractError); // no events
    expect(() => parseGrievanceStep({ id: ID, reference: "x", status: "resolved", due_at: ROW.due_at, days_left: 1 })).toThrow(ApiContractError); // no "changed"
    expect(() => parsePrivacyQueue({ ...samplePrivacyQueueJson(), counts: { grievances_open: "two" } })).toThrow(ApiContractError);
    expect(() => parsePrivacyQueue({ ...samplePrivacyQueueJson(), deletions: [{ ...samplePrivacyQueueJson().deletions[0], kind: "tenant" }] })).toThrow(ApiContractError);
    expect(() => parseRemoved({ removed: -1 })).toThrow(ApiContractError);
  });
  it("the 30-day clock in words, its tone, and the steps that can follow", () => {
    expect([daysText(12), daysText(1), daysText(0), daysText(-1), daysText(-2)]).toEqual(["12 days left", "1 day left", "Due today", "1 day late", "2 days late"]);
    expect([daysTone(-2, true), daysTone(5, true), daysTone(20, true), daysTone(-2, false)]).toEqual(["bad", "warn", "", ""]);
    expect(nextSteps("received")).toEqual(["acknowledged", "in_progress", "resolved", "rejected"]);
    expect(nextSteps("in_progress")).toEqual(["resolved", "rejected"]);
    expect(nextSteps("resolved")).toEqual([]);
  });
});

describe("who may (the sample refuses what the API refuses)", () => {
  it("owner and support read; finance and viewer are refused", async () => {
    for (const role of ["owner", "support"] as const) {
      expect((await readGrievances(role, "open", null)).ok).toBe(true);
      expect((await readPrivacyQueue(role)).ok).toBe(true);
      expect((await readGrievance(role, ID)).ok).toBe(true);
    }
    for (const role of ["finance", "viewer"] as const) {
      const got = await readGrievances(role, "open", null);
      expect(got.ok ? null : got.failure).toBe("no_access");
    }
  });
  it("the filters: open leaves out closed requests, overdue only late ones, all everything", async () => {
    const refs = async (f: "open" | "overdue" | "all") => {
      const got = await readGrievances("owner", f, null);
      return got.ok ? got.data.items.map((x) => x.reference) : [];
    };
    expect(await refs("open")).toEqual(["GR-2026-000012", "GR-2026-000015"]);
    expect(await refs("overdue")).toEqual(["GR-2026-000012"]);
    expect(await refs("all")).toHaveLength(sampleGrievancesJson().items.length);
  });
  it("Show contact gives the name and contact in clear; a closed request refuses a step (409 step_not_possible); only the owner removes from the waitlist", async () => {
    const open = await openGrievance("support", ID, "To answer by e-mail");
    expect(open.ok && open.data.contact).toBe("ravi@example.test");
    const step = await recordGrievanceStep("owner", ID, "acknowledged", null);
    expect(step.ok && step.data).toMatchObject({ status: "acknowledged", changed: true });
    const closed = await recordGrievanceStep("owner", "7d0c1a2b-0000-4000-8000-000000000003", "in_progress", null);
    expect(closed.ok ? null : closed.failure).toBe("step_not_possible");
    const back = await recordGrievanceStep("owner", "7d0c1a2b-0000-4000-8000-000000000002", "acknowledged", null);
    expect(back.ok && back.data.changed).toBe(false); // the same step again is a quiet no-op
    const support = await removeFromWaitlist("support", "a@b.in", "They asked");
    expect(support.ok ? null : support.failure).toBe("no_access");
    const owner = await removeFromWaitlist("owner", "a@b.in", "They asked");
    expect(owner.ok && owner.data.removed).toBe(1);
  });
});
