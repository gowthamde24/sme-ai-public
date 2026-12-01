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
import { metaFetchRecent, sourceErrorOf } from "./source-cards";

const T = "55555555-5555-4555-8555-555555555551";
beforeEach(() => {
  sent.calls.length = 0;
});

describe("fetch recent Facebook leads: the API call (meta-lead-ads.md, 1 Dec night)", () => {
  it("posts to the contract's address with no body and takes the four counts", async () => {
    sent.answer = { forms: 2, found: 7, added: 3, already: 4, leads: ["never read"] };
    expect(await metaFetchRecent("tok", T)).toEqual({ forms: 2, found: 7, added: 3, already: 4 });
    expect(sent.calls).toEqual([{ path: `/v1/tenants/${T}/lead-sources/meta/fetch-recent`, init: { method: "POST" } }]);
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
