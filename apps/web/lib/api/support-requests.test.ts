import { beforeEach, describe, expect, it, vi } from "vitest";

const request = vi.hoisted(() => vi.fn());
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { ApiContractError, ApiRequestError } from "./client";
import { createSupportRequest, listSupportRequests, parseRequest, readSetupState, supportToolOf, SUPPORT_TOOLS } from "./support-requests";

const T = "11111111-1111-4111-8111-111111111111";
const ID = "22222222-2222-4222-8222-222222222222";
const row = (over: Record<string, unknown> = {}) => ({ id: ID, tool: "hubspot", state: "open", created_at: "2026-12-05T10:00:00Z", closed_at: null, ...over });
beforeEach(() => request.mockReset());

describe("Have us set it up: the API's closed list of tools, and the page's own ids mapped onto it", () => {
  it("maps the Connectors page's ids to the API's words, with or without the in/out prefix, and refuses anything else", () => {
    expect(supportToolOf("sheet")).toBe("sheets");
    expect(supportToolOf("form")).toBe("website");
    expect(supportToolOf("facebook")).toBe("meta");
    expect(supportToolOf("portals")).toBe("email_forward");
    expect(supportToolOf("click_whatsapp")).toBe("click_to_whatsapp");
    expect(supportToolOf("out-hubspot")).toBe("hubspot");
    expect(supportToolOf("out:zoho_crm")).toBe("zoho_crm");
    expect(supportToolOf("web_address")).toBe("webhooks");
    for (const k of SUPPORT_TOOLS) expect(supportToolOf(k), k).toBe(k);
    for (const bad of ["", "nope", "constructor", "__proto__", "hubspot&x=1", "<b>", "toString"]) expect(supportToolOf(bad), bad).toBeNull();
  });
});

describe("the requests", () => {
  it("makes one request: 201 is new, 200 with exists is the one already open; the note goes only when there is one", async () => {
    request.mockResolvedValueOnce({ request: row() });
    expect(await createSupportRequest("tok", T, { tool: "hubspot" })).toMatchObject({ exists: false, request: { id: ID, tool: "hubspot", state: "open" } });
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/support/requests`, "tok", { method: "POST", body: JSON.stringify({ tool: "hubspot" }) });
    request.mockResolvedValueOnce({ request: row(), exists: true });
    expect((await createSupportRequest("tok", T, { tool: "hubspot", note: "call after 5" })).exists).toBe(true);
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/support/requests`, "tok", { method: "POST", body: JSON.stringify({ tool: "hubspot", note: "call after 5" }) });
  });
  it("reads a list strictly: a tool or a state that is not ours is a contract error", async () => {
    request.mockResolvedValueOnce({ items: [row(), row({ id: "33333333-3333-4333-8333-333333333333", tool: "zoho_crm", state: "done", closed_at: "2026-12-05T11:00:00Z" })] });
    expect((await listSupportRequests("tok", T)).map((r) => [r.tool, r.state])).toEqual([["hubspot", "open"], ["zoho_crm", "done"]]);
    expect(() => parseRequest(row({ tool: "evil" }))).toThrow(ApiContractError);
    expect(() => parseRequest(row({ state: "weird" }))).toThrow(ApiContractError);
    await expect(createSupportRequest("tok", "not-a-uuid", { tool: "hubspot" })).rejects.toThrow(ApiContractError);
  });
  it("the state of each tool is its newest request; a 404 (the switch is off) or any failure is null: the cards keep the plain link", async () => {
    request.mockResolvedValueOnce({ items: [row({ state: "open", created_at: "2026-12-05T12:00:00Z" }), row({ id: "44444444-4444-4444-8444-444444444444", state: "done", created_at: "2026-12-04T12:00:00Z", closed_at: "2026-12-04T13:00:00Z" })] });
    expect(await readSetupState("tok", T)).toEqual({ hubspot: "open" }); // newest first from the API: the first one wins
    request.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x"));
    expect(await readSetupState("tok", T)).toBeNull();
    request.mockRejectedValueOnce(new Error("network"));
    expect(await readSetupState("tok", T)).toBeNull();
  });
});
