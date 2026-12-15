import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiContractError } from "./client";

const apiRequest = vi.fn();
vi.mock("./client", async (importOriginal) => ({ ...(await importOriginal<typeof import("./client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { atWorkspaceLimit, getPlan, getWorkspaceLimit, parsePlan } from "./plan";

const TENANT = "22222222-2222-4222-8222-222222222222";
const BODY = { id: TENANT, name: "Acme", slug: "acme", role: "owner", plan: "free_trial", workspace_limit: 1, trial_started_at: "2026-10-01T09:00:00Z" };
beforeEach(() => vi.clearAllMocks());

describe("the plan", () => {
  it("is read from the tenant response, the three fields only", () => {
    expect(parsePlan(BODY)).toEqual({ plan: "free_trial", workspace_limit: 1, trial_started_at: "2026-10-01T09:00:00Z" });
  });
  it.each([
    [null], ["x"], [[]], [{}], [{ ...BODY, plan: "gold" }], [{ ...BODY, plan: undefined }], [{ ...BODY, workspace_limit: 0 }], [{ ...BODY, workspace_limit: 1.5 }], [{ ...BODY, workspace_limit: "1" }],
    [{ ...BODY, workspace_limit: 101 }], [{ ...BODY, trial_started_at: "yesterday" }], [{ ...BODY, trial_started_at: undefined }],
  ])("%j is a contract error", (json) => {
    expect(() => parsePlan(json)).toThrow(ApiContractError);
  });
  it("is read with the person's token from the tenant's own path", async () => {
    apiRequest.mockResolvedValue(BODY);
    expect(await getPlan("tok", TENANT)).toMatchObject({ plan: "free_trial", workspace_limit: 1 });
    expect(apiRequest).toHaveBeenCalledWith(`/v1/tenants/${TENANT}`, "tok");
  });
  it("shows nothing for a tenant response without the plan", async () => {
    apiRequest.mockResolvedValue({ id: TENANT, name: "Acme", slug: "acme", role: "owner" });
    await expect(getPlan("tok", TENANT)).rejects.toThrow(ApiContractError);
  });
});

describe("the Workspaces page's limit (owner, 15 Dec 2026: an Owner at the limit never meets the refusal)", () => {
  beforeEach(() => apiRequest.mockReset());
  it("reads only workspace_limit, whatever the plan id", async () => {
    apiRequest.mockResolvedValueOnce({ id: TENANT, plan: "growth", workspace_limit: 3 });
    expect(await getWorkspaceLimit("tok", TENANT)).toBe(3);
    expect(apiRequest).toHaveBeenCalledWith(`/v1/tenants/${TENANT}`, "tok");
    for (const bad of [{}, { workspace_limit: 0 }, { workspace_limit: "1" }, { workspace_limit: 101 }, null]) {
      apiRequest.mockResolvedValueOnce(bad);
      await expect(getWorkspaceLimit("tok", TENANT)).rejects.toBeInstanceOf(ApiContractError);
    }
  });
  it("at the limit = owned >= the largest limit among the owned (at least 1); nothing owned or a failed read = not at the limit", async () => {
    expect(await atWorkspaceLimit("tok", [])).toBe(false);
    expect(apiRequest).not.toHaveBeenCalled();
    apiRequest.mockResolvedValueOnce({ workspace_limit: 1 });
    expect(await atWorkspaceLimit("tok", ["a"])).toBe(true);
    apiRequest.mockResolvedValueOnce({ workspace_limit: 1 }).mockResolvedValueOnce({ workspace_limit: 3 });
    expect(await atWorkspaceLimit("tok", ["a", "b"])).toBe(false);
    apiRequest.mockResolvedValueOnce({ workspace_limit: 2 }).mockResolvedValueOnce({ workspace_limit: 1 });
    expect(await atWorkspaceLimit("tok", ["a", "b"])).toBe(true);
    apiRequest.mockRejectedValueOnce(new Error("down"));
    expect(await atWorkspaceLimit("tok", ["a"])).toBe(false);
  });
});
