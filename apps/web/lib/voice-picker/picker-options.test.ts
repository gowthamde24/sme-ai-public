import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ preview: vi.fn(), put: vi.fn() }));
vi.mock("@/lib/api/voice-options", () => ({ postOptionsPreview: (...a: unknown[]) => h.preview(...a), putVoiceWithOptions: (...a: unknown[]) => h.put(...a) }));

import { ApiRequestError } from "@/lib/api/client";

import { cleanOptions, type OptionVoice } from "./options";
import { hearWithOptions, saveVoiceWithOptions } from "./source";
import { parseWithOptions as parsePicker } from "./with-options";

const CTX = { token: "tok", tenantId: "66666666-6666-4666-8666-666666666666" };
const item = (over: Record<string, unknown> = {}) => ({ id: "te-ramya", name: "Ramya", label: "Warm", gender: "female", tags: ["warm"], recommended: true, default: true, sample_url: null, ...over });
const list = (voices: unknown[], over: Record<string, unknown> = {}) => ({ gender: "female", languages: [{ language: "te", default_id: "te-ramya", chosen_id: null, active_id: "te-ramya", voices }], ...over });
const CONTROLS = { speed: { min: 0.75, max: 1.25, step: 0.05, default: 1 }, volume: { min: 0.5, max: 1.5, step: 0.1, default: 1 }, address: ["auto", "andi", "sir", "madam"], style: ["auto", "friendly", "quick"] };

beforeEach(() => {
  vi.stubEnv("VOICE_PICKER_SCREENS", "1");
  h.preview.mockReset();
  h.put.mockReset();
});

describe("the voice list with options (C1's voice-options-preview.md, section 2)", () => {
  it("reads each voice's `controls`, `no_controls` and `saved_options`, and the top-level `option_presets`", () => {
    const p = parsePicker(list([item({ controls: CONTROLS, no_controls: ["pitch", "variation"], saved_options: { speed: 1.1, address: "andi" } })], { option_presets: [{ id: "calm", name: "Calm", options: { speed: 0.9, volume: 1 } }, { id: "bad id", name: "x", options: {} }] }))!;
    const v = p.voices[0] as OptionVoice;
    expect(Object.keys(v.controls!)).toEqual(["speed", "volume", "address", "style"]);
    expect(v.noControls).toEqual(["pitch", "variation"]);
    expect(v.savedOptions).toEqual({ speed: 1.1, address: "andi" });
    expect(p.optionPresets).toEqual([{ id: "calm", name: "Calm", options: { speed: 0.9, volume: 1 } }]);
  });
  it("an older answer (no controls, no presets) still reads: no controls, no Adjust button", () => {
    const p = parsePicker(list([item()]))!;
    expect((p.voices[0] as OptionVoice).controls).toBeUndefined();
    expect(p.optionPresets).toEqual([]);
  });
  it("a tuned voice keeps the owner's NAME (data) next to its badge note; nothing is decided from the id", () => {
    const p = parsePicker(list([item({ id: "te-ramya_vani", name: "Vani", tuned: true, base_voice_id: "te-ramya", tuned_note: "Delivery: pace 1.1.", provider: "cartesia", controls: CONTROLS })]))!;
    expect(p.voices[0]).toMatchObject({ id: "te-ramya_vani", name: "Vani", tuned: true, baseVoiceId: "te-ramya", tunedNote: "Delivery: pace 1.1.", provider: "cartesia" });
    const plain = parsePicker(list([item({ id: "te-ramya_call1", name: "Ramya" })]))!; // a `_call1` id is NOT tuned unless the data says tuned
    expect(plain.voices[0].tuned).toBeUndefined();
  });
});

describe("what the browser may send to the server action", () => {
  it("only the six known keys, small finite numbers, words from the two lists; anything else is refused whole", () => {
    expect(cleanOptions({ speed: 1.1, volume: null, address: "madam", style: "calm_caring", extra: "x" })).toEqual({ speed: 1.1, volume: null, address: "madam", style: "calm_caring" });
    for (const bad of [null, [], "x", { speed: "1" }, { speed: 99 }, { speed: Infinity }, { address: "boss" }, { style: "angry" }]) expect(cleanOptions(bad)).toBeNull();
  });
});

describe("Hear it with ALL the options (server side)", () => {
  const ok = { previewId: "9f1c0e2a7b44d3a1" };
  it("sends the language, the voice and every cleaned option in ONE call", async () => {
    h.preview.mockResolvedValue(ok);
    const out = await hearWithOptions(CTX, "te", "te-ramya", { speed: 1.1, volume: null, address: "madam", style: null, junk: 1 });
    expect(out).toEqual({ ok: true, data: ok });
    expect(h.preview).toHaveBeenCalledTimes(1);
    expect(h.preview).toHaveBeenCalledWith("tok", CTX.tenantId, { language: "te", voice_id: "te-ramya", speed: 1.1, volume: null, address: "madam", style: null });
  });
  it("the test mode and the off mode have no sound; a bad language, voice or option is refused before anything is asked", async () => {
    vi.stubEnv("VOICE_PICKER_SCREENS", "mock");
    expect(await hearWithOptions(CTX, "te", "te-ramya", {})).toEqual({ ok: false, error: "not_available" });
    vi.stubEnv("VOICE_PICKER_SCREENS", "");
    expect(await hearWithOptions(CTX, "te", "te-ramya", {})).toEqual({ ok: false, error: "not_available" });
    vi.stubEnv("VOICE_PICKER_SCREENS", "1");
    for (const [language, voice, options] of [["xx", "te-ramya", {}], ["te", "../x", {}], ["te", "te-ramya", { speed: 99 }], ["te", 5, {}]] as [string, unknown, unknown][]) expect((await hearWithOptions(CTX, language, voice, options)).ok).toBe(false);
    expect(h.preview).not.toHaveBeenCalled();
  });
  it("each answer of the API is one closed word", async () => {
    const cases: [ApiRequestError, string][] = [
      [new ApiRequestError(404, "no_preview", "x"), "not_available"],
      [new ApiRequestError(429, "rate_limited", "x"), "rate"],
      [new ApiRequestError(503, "preview_unavailable", "x"), "unavailable"],
      [new ApiRequestError(422, "option_not_supported", "x"), "not_supported"],
      [new ApiRequestError(422, "option_out_of_range", "x"), "out_of_range"],
      [new ApiRequestError(422, "unknown_voice", "x"), "unknown_voice"],
      [new ApiRequestError(403, "forbidden", "x"), "forbidden"],
      [new ApiRequestError(500, "boom", "x"), "down"],
    ];
    for (const [err, word] of cases) {
      h.preview.mockRejectedValueOnce(err);
      expect(await hearWithOptions(CTX, "te", "te-ramya", {})).toEqual({ ok: false, error: word });
    }
  });
});

describe("Use this voice with the options that were heard (server side)", () => {
  const picker = { gender: "female", voices: [], choices: {}, active: {}, fake: false };
  it("sends the voice, the options and the preview id in the one PUT", async () => {
    h.put.mockResolvedValue(picker);
    expect(await saveVoiceWithOptions(CTX, "te", "te-ramya", { speed: 1.1, address: "andi" }, "9f1c0e2a7b44d3a1")).toEqual({ ok: true, data: picker });
    expect(h.put).toHaveBeenCalledWith("tok", CTX.tenantId, "te", "te-ramya", { speed: 1.1, address: "andi" }, "9f1c0e2a7b44d3a1");
  });
  it("sir and madam are sent like andi (owner, 2 Dec 2026): the one PUT carries the chosen word and the heard id", async () => {
    h.put.mockResolvedValue(picker);
    for (const address of ["sir", "madam"]) expect((await saveVoiceWithOptions(CTX, "te", "te-ramya", { address }, "9f1c0e2a7b44d3a1")).ok).toBe(true);
    expect(h.put).toHaveBeenCalledTimes(2);
    expect(h.put).toHaveBeenLastCalledWith("tok", CTX.tenantId, "te", "te-ramya", { address: "madam" }, "9f1c0e2a7b44d3a1");
  });
  it("no preview id, or one that is not an id, is 'press Hear it' and nothing is sent", async () => {
    for (const heard of [undefined, "", "x", "ZZZZ", 5]) expect(await saveVoiceWithOptions(CTX, "te", "te-ramya", {}, heard)).toEqual({ ok: false, error: "not_heard" });
    expect(h.put).not.toHaveBeenCalled();
  });
  it("409 options_not_heard is its own word; an API from before the change that still refuses sir/madam (422 address_not_saveable) reads as 'not accepted'", async () => {
    h.put.mockRejectedValueOnce(new ApiRequestError(409, "options_not_heard", "x"));
    expect(await saveVoiceWithOptions(CTX, "te", "te-ramya", {}, "9f1c0e2a7b44d3a1")).toEqual({ ok: false, error: "not_heard" });
    h.put.mockRejectedValueOnce(new ApiRequestError(422, "address_not_saveable", "x"));
    expect(await saveVoiceWithOptions(CTX, "te", "te-ramya", {}, "9f1c0e2a7b44d3a1")).toEqual({ ok: false, error: "invalid" });
  });
});
