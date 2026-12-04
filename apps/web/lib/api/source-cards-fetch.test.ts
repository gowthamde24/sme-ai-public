// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from "vitest";

const sent = vi.hoisted(() => ({ calls: [] as { path: string; init?: RequestInit }[], answer: null as unknown }));
vi.mock("./client", async (original) => ({
  ...(await original<typeof import("./client")>()),
  apiRequest: async (path: string, _token: string, init?: RequestInit) => {
    sent.calls.push({ path, init });
    return sent.answer;
  },
}));

import { ApiContractError, ApiRequestError } from "./client";
import { metaFetchOutcome, metaFetchRecent, sourceErrorOf } from "./source-cards";

const T = "55555555-5555-4555-8555-555555555551";
beforeEach(() => {
  sent.calls.length = 0;
});

describe("fetch recent Facebook leads: the API call (meta-lead-ads.md, 1 Dec night)", () => {
  it("posts to the contract's address with no body and takes the four counts", async () => {
    sent.answer = { forms: 2, found: 7, added: 3, already: 4, leads: ["never read"] };
    expect(await metaFetchRecent("tok", T)).toEqual({ forms: 2, found: 7, added: 3, already: 4, outcome: null }); // an older API sends no outcome
    expect(sent.calls).toEqual([{ path: `/v1/tenants/${T}/lead-sources/meta/fetch-recent`, init: { method: "POST" } }]);
  });
  it("reads what became of the leads (C1, 3 Dec): queued, pending, stored, the skips by closed reason, the summary word", async () => {
    const outcome = { queued: 3, pending: 1, stored: 1, skipped: { no_contact: 1, invalid: 0, other: 0 }, summary: "waiting", reason: "no_contact", plain: "never read" };
    sent.answer = { forms: 1, found: 3, added: 3, already: 0, outcome };
    expect((await metaFetchRecent("tok", T)).outcome).toEqual({ queued: 3, pending: 1, stored: 1, skipped: { no_contact: 1, invalid: 0, other: 0 }, summary: "waiting", reason: "no_contact" });
    for (const bad of [null, [], { queued: 1 }, { ...outcome, summary: "weird" }, { ...outcome, stored: -1 }, { ...outcome, skipped: { no_contact: "1", invalid: 0, other: 0 } }]) {
      sent.answer = { forms: 1, found: 1, added: 1, already: 0, outcome: bad };
      expect((await metaFetchRecent("tok", T)).outcome, JSON.stringify(bad)).toBeNull(); // never half read, never an error for the press itself
    }
    sent.answer = { forms: 1, found: 1, added: 1, already: 0, outcome: { ...outcome, reason: "invented" } };
    expect((await metaFetchRecent("tok", T)).outcome?.reason).toBeNull(); // only C1's three words
  });
  it("polls the outcome of the last 24 hours: GET, no body; null when the API has none", async () => {
    sent.answer = { outcome: { queued: 1, pending: 0, stored: 1, skipped: { no_contact: 0, invalid: 0, other: 0 }, summary: "all_stored", reason: null } };
    expect((await metaFetchOutcome("tok", T))?.summary).toBe("all_stored");
    expect(sent.calls.at(-1)).toEqual({ path: `/v1/tenants/${T}/lead-sources/meta/fetch-recent`, init: undefined });
    sent.answer = { outcome: null };
    expect(await metaFetchOutcome("tok", T)).toBeNull();
  });
  it("an answer without four whole counts is not shown as a result", async () => {
    for (const answer of [null, {}, { forms: 1, found: "7", added: 0, already: 0 }, { forms: 1, found: -1, added: 0, already: 0 }, { forms: 1, found: 1.5, added: 0, already: 0 }, { forms: 1, found: 1, added: 0 }]) {
      sent.answer = answer;
      await expect(metaFetchRecent("tok", T), JSON.stringify(answer)).rejects.toBeInstanceOf(ApiContractError);
    }
  });
  it("turns each refusal of the contract into a closed word", () => {
    const said = (status: number, code: string) => sourceErrorOf(new ApiRequestError(status, code, "the API's own English"));
    expect(said(404, "not_found")).toBe("notavailable");
    expect(said(409, "not_connected")).toBe("notconnected");
    expect(said(409, "meta_permission_missing")).toBe("meta_permission");
    expect(said(429, "meta_try_later")).toBe("slow");
    expect(said(502, "meta_unavailable")).toBe("down");
    expect(said(503, "meta_secret_unavailable")).toBe("down");
    expect(said(503, "meta_receiving_unavailable")).toBe("notavailable");
    expect(said(403, "mfa_required")).toBe("mfa"); // not "only the Owner and Admins"
    expect(said(403, "forbidden")).toBe("forbidden");
  });
});
