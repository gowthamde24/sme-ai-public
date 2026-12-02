import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiAuthError } from "@/lib/api/client";

const requireUser = vi.fn();
const fetchTenant = vi.fn();
const save = vi.fn();
const hear = vi.fn();
const example = vi.fn();
const hearOptions = vi.fn();
const saveOptions = vi.fn();
const revalidatePath = vi.fn();
vi.mock("next/cache", () => ({ revalidatePath: (...a: unknown[]) => revalidatePath(...a) }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`redirect:${to}`); } }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => requireUser() }));
vi.mock("@/lib/api/client", async (orig) => ({ ...(await orig<typeof import("@/lib/api/client")>()), fetchTenant: (...a: unknown[]) => fetchTenant(...a) }));
vi.mock("@/lib/voice-picker/source", () => ({ saveVoiceChoice: (...a: unknown[]) => save(...a), hearActive: (...a: unknown[]) => hear(...a), toneExample: (...a: unknown[]) => example(...a), hearWithOptions: (...a: unknown[]) => hearOptions(...a), saveVoiceWithOptions: (...a: unknown[]) => saveOptions(...a) }));

import { chooseVoiceAction, hearOptionsAction, hearVoiceAction, toneExampleAction, useVoiceOptionsAction } from "./voice-picker-actions";

const T = "22222222-2222-4222-8222-222222222222";
beforeEach(() => {
  vi.clearAllMocks();
  requireUser.mockResolvedValue({ accessToken: "tok" });
  fetchTenant.mockResolvedValue({ role: "owner" });
  save.mockResolvedValue({ ok: true, data: {} });
});

describe("the voice picker's move", () => {
  it("the Owner and an Admin choose a voice (or null for the default) and the settings page is read again", async () => {
    expect(await chooseVoiceAction(T, "hi", "hi-esha")).toEqual({ ok: true });
    expect(save).toHaveBeenCalledWith({ token: "tok", tenantId: T }, "hi", "hi-esha");
    fetchTenant.mockResolvedValue({ role: "admin" });
    expect(await chooseVoiceAction(T, "hi", null)).toEqual({ ok: true });
    expect(revalidatePath).toHaveBeenCalledWith(`/app/tenants/${T}/settings`);
  });
  it("Sales and Viewers, and a workspace id that is not a uuid, are refused without a request", async () => {
    fetchTenant.mockResolvedValue({ role: "sales" });
    expect(await chooseVoiceAction(T, "hi", null)).toEqual({ ok: false, error: "forbidden" });
    expect(await chooseVoiceAction("nope", "hi", null)).toEqual({ ok: false, error: "forbidden" });
    expect(save).not.toHaveBeenCalled();
  });
  it("the source's refusal is passed on as its closed word; a rejected session goes to sign in", async () => {
    save.mockResolvedValue({ ok: false, error: "invalid" });
    expect(await chooseVoiceAction(T, "hi", "x")).toEqual({ ok: false, error: "invalid" });
    fetchTenant.mockRejectedValue(new ApiAuthError());
    await expect(chooseVoiceAction(T, "hi", null)).rejects.toThrow("redirect:/login");
  });
});

describe("the voice card's live Hear it and its tone example", () => {
  it("Hear it is for the Owner and an Admin only, asks the source for the voice (and tone) named, or the voice in force and passes its answer on", async () => {
    hear.mockResolvedValue({ ok: true, data: { audio: null, fake: true } });
    expect(await hearVoiceAction(T, "te")).toEqual({ ok: true, preview: { audio: null, fake: true } });
    expect(hear).toHaveBeenCalledWith({ token: "tok", tenantId: T }, "te", null, null);
    await hearVoiceAction(T, "te", "te-kavitha", "quick");
    expect(hear).toHaveBeenLastCalledWith({ token: "tok", tenantId: T }, "te", "te-kavitha", "quick");
    hear.mockResolvedValue({ ok: false, error: "rate" });
    expect(await hearVoiceAction(T, "te")).toEqual({ ok: false, error: "rate" });
    fetchTenant.mockResolvedValue({ role: "sales" });
    hear.mockClear();
    expect(await hearVoiceAction(T, "te")).toEqual({ ok: false, error: "forbidden" });
    expect(await hearVoiceAction("nope", "te")).toEqual({ ok: false, error: "forbidden" });
    expect(hear).not.toHaveBeenCalled();
  });
  it("the tone example is the source's text, or null for anybody who may not ask", async () => {
    example.mockResolvedValue("Hello");
    expect(await toneExampleAction(T, "te", "quick")).toBe("Hello");
    expect(example).toHaveBeenCalledWith({ token: "tok", tenantId: T }, "te", "quick");
    fetchTenant.mockResolvedValue({ role: "viewer" });
    expect(await toneExampleAction(T, "te", "quick")).toBeNull();
  });
});

describe("the Adjust panel's two moves (voice options)", () => {
  it("Hear it with all the options: the Owner or an Admin; the answer is the sample", async () => {
    hearOptions.mockResolvedValue({ ok: true, data: { previewId: "9f1c0e2a7b44d3a1" } });
    expect(await hearOptionsAction(T, "te", "te-ramya", { speed: 1.1 })).toEqual({ ok: true, preview: { previewId: "9f1c0e2a7b44d3a1" } });
    expect(hearOptions).toHaveBeenCalledWith({ token: "tok", tenantId: T }, "te", "te-ramya", { speed: 1.1 });
    fetchTenant.mockResolvedValue({ role: "admin" });
    expect((await hearOptionsAction(T, "te", "te-ramya", {})).ok).toBe(true);
  });
  it("Sales, Viewers and a bad workspace id are refused before any sample is made (each one is paid)", async () => {
    for (const role of ["sales", "viewer"]) {
      fetchTenant.mockResolvedValue({ role });
      expect(await hearOptionsAction(T, "te", "te-ramya", {})).toEqual({ ok: false, error: "forbidden" });
    }
    expect(await hearOptionsAction("nope", "te", "te-ramya", {})).toEqual({ ok: false, error: "forbidden" });
    expect(hearOptions).not.toHaveBeenCalled();
  });
  it("a refusal passes as its closed word", async () => {
    hearOptions.mockResolvedValue({ ok: false, error: "rate" });
    expect(await hearOptionsAction(T, "te", "te-ramya", {})).toEqual({ ok: false, error: "rate" });
  });
  it("Use this voice sends the heard id; success reads the pages again; a refusal changes nothing", async () => {
    saveOptions.mockResolvedValue({ ok: true, data: {} });
    expect(await useVoiceOptionsAction(T, "te", "te-ramya", { speed: 1.1 }, "9f1c0e2a7b44d3a1")).toEqual({ ok: true });
    expect(saveOptions).toHaveBeenCalledWith({ token: "tok", tenantId: T }, "te", "te-ramya", { speed: 1.1 }, "9f1c0e2a7b44d3a1");
    expect(revalidatePath).toHaveBeenCalledWith(`/app/tenants/${T}/my-assistant`);
    revalidatePath.mockClear();
    saveOptions.mockResolvedValue({ ok: false, error: "not_heard" });
    expect(await useVoiceOptionsAction(T, "te", "te-ramya", {}, "9f1c0e2a7b44d3a1")).toEqual({ ok: false, error: "not_heard" });
    expect(revalidatePath).not.toHaveBeenCalled();
    fetchTenant.mockResolvedValue({ role: "sales" });
    expect(await useVoiceOptionsAction(T, "te", "te-ramya", {}, "9f1c0e2a7b44d3a1")).toEqual({ ok: false, error: "forbidden" });
  });
  it("a signed-out person goes to the sign-in page", async () => {
    fetchTenant.mockRejectedValue(new ApiAuthError("x"));
    await expect(hearOptionsAction(T, "te", "te-ramya", {})).rejects.toThrow("redirect:/login");
  });
});
