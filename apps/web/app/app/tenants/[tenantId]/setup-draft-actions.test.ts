import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ user: vi.fn(), tenant: vi.fn(), request: vi.fn() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => h.user() }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: (...a: unknown[]) => h.tenant(...a), apiRequest: (...a: unknown[]) => h.request(...a) }));

import { MAX_SETUP_FILE_BYTES } from "@/components/v2/app/setup/onego/logic";
import { ApiAuthError, ApiRequestError } from "@/lib/api/client";

import { setupConfirmAction, setupDraftAction, setupKnowsAction } from "./setup-draft-actions";
import { POST } from "./setup-draft/route";

const T = "22222222-2222-4222-8222-222222222222";
const DRAFT = { draft_id: "d.1", answers: [{ field: "town", value: "Hindupur", words: "in Hindupur" }], missing: ["name"] };
const parsed = { draftId: "d.1", answers: DRAFT.answers, missing: ["name"] };
const role = (r: string) => h.tenant.mockResolvedValue({ role: r });
const text = { text: " my shop ", language: "te" };
const town = { draftId: "d.1", field: "town", value: "Hindupur" };
const send = async (body: BodyInit = "photo", query = "ending=jpg&language=kn", headers: Record<string, string> = { "sec-fetch-site": "same-origin" }, id = T) => POST(new NextRequest(`http://x/app/tenants/${id}/setup-draft?${query}`, { method: "POST", headers, body }), { params: Promise.resolve({ tenantId: id }) });
const paths = () => h.request.mock.calls.map(([p]) => String(p).split("/ai-assistant/")[1]);

beforeEach(() => {
  h.user.mockReset().mockResolvedValue({ accessToken: "tok" });
  h.tenant.mockReset();
  h.request.mockReset().mockImplementation(async (path: string) => (path.endsWith("/draft") ? DRAFT : path.endsWith("/confirm") ? { field: "town", saved: true, where: "profile" } : { odd: true }));
  role("owner");
});

describe("items_skipped (C1 #1710)", () => {
  it("a confirm whose list entries were already on another list says how many; none (or an older API) says nothing", async () => {
    const items = { draftId: "d.1", field: "items", value: [{ name: "Saree" }] };
    h.request.mockImplementation(async (path: string) => (path.endsWith("/confirm") ? { field: "items", saved: true, where: "sell_list", items_skipped: 2 } : { odd: true }));
    expect(await setupConfirmAction(T, items)).toEqual({ ok: true, knows: null, skipped: 2 });
    h.request.mockImplementation(async (path: string) => (path.endsWith("/confirm") ? { field: "items", saved: true, where: "sell_list" } : { odd: true }));
    expect(await setupConfirmAction(T, items)).toEqual({ ok: true, knows: null });
  });
});

describe("who may", () => {
  it("the Owner and an Admin draft and confirm; the API then says which answers are the Owner's", async () => {
    for (const r of ["owner", "admin"]) {
      role(r);
      expect(await setupDraftAction(T, text)).toEqual({ ok: true, draft: parsed });
      expect(await (await send()).json()).toEqual({ ok: true, data: parsed });
      expect(await setupConfirmAction(T, town)).toEqual({ ok: true, knows: null });
    }
    h.request.mockRejectedValueOnce(new ApiRequestError(403, "forbidden_field", "Only the Owner can set this."));
    expect(await setupConfirmAction(T, town)).toEqual({ ok: false, code: "forbidden_field" });
  });
  it("Sales, a Viewer and another workspace's id reach nothing", async () => {
    for (const r of ["sales", "viewer"]) {
      role(r);
      expect(await setupDraftAction(T, text)).toEqual({ ok: false, code: "forbidden" });
      expect(await setupConfirmAction(T, town)).toEqual({ ok: false, code: "forbidden" });
      expect(await setupKnowsAction(T)).toBeNull();
      expect(await (await send()).json()).toEqual({ ok: false, code: "forbidden" });
    }
    role("owner");
    expect(await setupDraftAction("x", text)).toEqual({ ok: false, code: "failed" });
    expect((await send("a", undefined, undefined, "x")).status).toBe(404);
    expect(h.request).not.toHaveBeenCalled();
  });
  it("a lapsed sign-in is a word everywhere, never a move to another page", async () => {
    const out = { ok: false, code: "signed_out" };
    const all = async () => {
      expect(await setupDraftAction(T, text)).toEqual(out);
      expect(await setupConfirmAction(T, town)).toEqual(out);
      expect(await setupKnowsAction(T)).toBeNull();
      expect(await (await send()).json()).toEqual(out);
    };
    h.request.mockRejectedValue(new ApiAuthError("x"));
    await all();
    h.tenant.mockRejectedValue(new ApiAuthError("x"));
    await all();
    h.user.mockRejectedValue(new Error("NEXT_REDIRECT"));
    await all();
  });
});

describe("the draft", () => {
  it("text: trimmed, in the person's language, never empty; nothing usable is nothing_found", async () => {
    await setupDraftAction(T, text);
    expect(JSON.parse(h.request.mock.lastCall?.[2].body)).toEqual({ kind: "text", text: "my shop", language: "te" });
    expect(await setupDraftAction(T, { text: " ", language: "te" })).toEqual({ ok: false, code: "invalid" });
    h.request.mockResolvedValueOnce({ draft_id: "d", answers: [], missing: [] });
    expect(await setupDraftAction(T, text)).toEqual({ ok: false, code: "nothing_found" });
  });
  it("file: the bytes as base64 with a plain name; only from this site; kind and size checked again", async () => {
    await send();
    expect(JSON.parse(h.request.mock.lastCall?.[2].body)).toEqual({ kind: "file", filename: "file.jpg", content_base64: Buffer.from("photo").toString("base64"), language: "kn" });
    h.request.mockClear();
    expect((await send("a", undefined, { "sec-fetch-site": "cross-site" })).status).toBe(404);
    expect(await (await send("a", "ending=exe")).json()).toEqual({ ok: false, code: "file_type" });
    expect(await (await send("", "ending=pdf")).json()).toEqual({ ok: false, code: "file_unreadable" });
    expect(await (await send(new Uint8Array(MAX_SETUP_FILE_BYTES + 1), "ending=pdf")).json()).toEqual({ ok: false, code: "file_too_large" });
    expect(h.request).not.toHaveBeenCalled();
  });
  it("never logs, also when it fails", async () => {
    const spies = (["log", "info", "warn", "error"] as const).map((m) => vi.spyOn(console, m).mockImplementation(() => {}));
    h.request.mockRejectedValue(new ApiRequestError(500, "boom", "my shop"));
    expect(await setupDraftAction(T, text)).toEqual({ ok: false, code: "failed" });
    expect(await (await send()).json()).toEqual({ ok: false, code: "failed" });
    for (const s of spies) { expect(s).not.toHaveBeenCalled(); s.mockRestore(); }
  });
});

describe("an older API without the draft (23 Dec)", () => {
  it("its 404 is unavailable for the text and for a file, so the page can take the one-go start away", async () => {
    h.request.mockRejectedValue(new ApiRequestError(404, "not_found", "Not Found"));
    expect(await setupDraftAction(T, text)).toEqual({ ok: false, code: "unavailable" });
    expect(await (await send()).json()).toEqual({ ok: false, code: "unavailable" });
  });
  it("a confirm's 404 is still an expired draft, never unavailable", async () => {
    h.request.mockRejectedValue(new ApiRequestError(404, "not_found", "Not Found"));
    expect(await setupConfirmAction(T, town)).toEqual({ ok: false, code: "draft_expired" });
  });
});

describe("the confirm", () => {
  it("sends the value it was given, then reads what the assistant knows; a failed read does not undo the save", async () => {
    h.request.mockImplementation(async (path: string) => { if (path.endsWith("/knows")) throw new ApiAuthError("x"); return { field: "town", saved: true, where: "profile" }; });
    expect(await setupConfirmAction(T, { ...town, value: "Edited" })).toEqual({ ok: true, knows: null });
    expect(paths()).toEqual(["setup/confirm", "knows"]);
    expect(JSON.parse(h.request.mock.calls[0][2].body)).toEqual({ draft_id: "d.1", field: "town", value: "Edited" });
  });
  it("is not saved without saved: true, and an odd value never leaves", async () => {
    h.request.mockResolvedValueOnce({ field: "town", saved: false });
    expect(await setupConfirmAction(T, town)).toEqual({ ok: false, code: "failed" });
    expect(paths()).toEqual(["setup/confirm"]);
    h.request.mockClear();
    for (const bad of [{ ...town, field: "owner" }, { ...town, value: 4 }, { ...town, draftId: "" }, { draftId: "d", field: "items", value: [{ name: "A" }, {}] }]) expect(await setupConfirmAction(T, bad)).toEqual({ ok: false, code: "invalid" });
    expect(h.request).not.toHaveBeenCalled();
    h.request.mockRejectedValueOnce(new ApiRequestError(410, "draft_expired", "x"));
    expect(await setupConfirmAction(T, town)).toEqual({ ok: false, code: "draft_expired" });
    h.request.mockRejectedValueOnce(new ApiRequestError(404, "not_found", "x")); // not this person's draft
    expect(await setupConfirmAction(T, town)).toEqual({ ok: false, code: "draft_expired" });
  });
});
