import { describe, expect, it } from "vitest";

import { isListenOnly, parseControls, parseNoControls, parsePreview, parseSavedOptions, previewBody, sameOptions, saveOptions, snap, type Controls } from "./options";

const SARVAM = { speed: { min: 0.75, max: 1.25, step: 0.05, default: 1.0 }, volume: { min: 0.5, max: 1.5, step: 0.1, default: 1.0 }, pitch: { min: -0.3, max: 0.3, step: 0.05, default: 0 }, variation: { min: 0.3, max: 0.9, step: 0.05, default: 0.5 }, address: ["auto", "andi", "sir", "madam"], style: ["auto", "friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident"] };
const CARTESIA_TE = { speed: SARVAM.speed, volume: SARVAM.volume, address: SARVAM.address, style: SARVAM.style };
const wav = "UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAAA=";

describe("the controls of one voice (C1's voice-options-preview.md, section 2)", () => {
  it("only what is a key of `controls` is a control; a number control needs a sane range", () => {
    const c = parseControls(CARTESIA_TE)!;
    expect(Object.keys(c).sort()).toEqual(["address", "speed", "style", "volume"]);
    expect(c.pitch).toBeUndefined();
    expect(c.speed).toEqual({ min: 0.75, max: 1.25, step: 0.05, default: 1 });
    expect(parseControls({ speed: { min: 1, max: 1, step: 0.1, default: 1 } })).toBeNull(); // min = max: not a control
    expect(parseControls({ speed: { min: 0.75, max: 1.25, step: 0, default: 1 } })).toBeNull();
    expect(parseControls({ speed: { min: 0.75, max: 1.25, step: 0.05, default: 2 } })).toBeNull(); // default outside its range
    expect(parseControls(null)).toBeNull();
    expect(parseControls({})).toBeNull();
  });
  it("address and style are lists; unknown words are dropped; a list with one word is no choice", () => {
    const c = parseControls({ address: ["auto", "sir", "boss"], style: ["auto"] })!;
    expect(c.address).toEqual(["auto", "sir"]);
    expect(c.style).toBeUndefined();
  });
  it("`no_controls` names only the four numbers (for 'This voice has no pitch setting')", () => {
    expect(parseNoControls(["pitch", "variation", "address", "x"])).toEqual(["pitch", "variation"]);
    expect(parseNoControls(undefined)).toEqual([]);
  });
  it("saved options start the panel, but only values the voice could take (rounded to the step)", () => {
    const c = parseControls(CARTESIA_TE)!;
    expect(parseSavedOptions({ speed: 1.1, volume: 1, address: "andi", style: "calm_caring", pitch: 0.1 }, c)).toEqual({ speed: 1.1, volume: 1, address: "andi", style: "calm_caring" });
    expect(parseSavedOptions({ speed: 9, address: "madam" }, c)).toEqual({ address: "madam" });
    expect(parseSavedOptions(null, c)).toBeNull();
    expect(parseSavedOptions({ speed: 1.1 }, null)).toBeNull();
  });
});

describe("the request: ALL values in one body, only the controls the voice has", () => {
  const c = parseControls(CARTESIA_TE) as Controls;
  it("every control of the voice is in the body (null = the voice's own); a control it does not have is never sent", () => {
    expect(previewBody("te", "te-bhavani", c, { speed: 1.1, address: "madam", style: "calm_caring" })).toEqual({ language: "te", voice_id: "te-bhavani", speed: 1.1, volume: null, address: "madam", style: "calm_caring" });
    const body = previewBody("te", "te-bhavani", c, { pitch: 0.2, variation: 0.8 });
    expect(Object.keys(body)).not.toContain("pitch");
    expect(Object.keys(body)).not.toContain("variation");
  });
  it("numbers are rounded to their step and kept in range, with no float noise", () => {
    const sp = c.speed!;
    expect([1.07, 1.1, 1.4, 0.2, 0.9500000001].map((x) => snap(x, sp))).toEqual([1.05, 1.1, 1.25, 0.75, 0.95]);
    expect(snap(0.3 + 0.6, SARVAM.variation)).toBe(0.9);
  });
  it("a word the voice's list does not hold is sent as null, not guessed", () => {
    const fr = parseControls({ style: ["auto", "quick"], address: ["auto", "andi"] })!;
    expect(previewBody("hi", "hi-sanya", fr, { style: "cheerful", address: "sir" })).toMatchObject({ style: null, address: null });
  });
  it("a save drops language and voice (they are beside it in the PUT) and keeps the same values", () => {
    expect(saveOptions(c, { speed: 1.1, address: "andi" })).toEqual({ speed: 1.1, volume: null, address: "andi", style: null });
  });
  it("sir and madam are for listening only; the screen asks isListenOnly before it saves", () => {
    expect(isListenOnly("sir")).toBe(true);
    expect(isListenOnly("madam")).toBe(true);
    expect(isListenOnly("andi")).toBe(false);
    expect(isListenOnly("auto")).toBe(false);
    expect(isListenOnly(null)).toBe(false);
  });
  it("what is on the screen is what was heard only when every value is the same after rounding", () => {
    expect(sameOptions(c, { speed: 1.1 }, { speed: 1.1, volume: null })).toBe(true);
    expect(sameOptions(c, { speed: 1.1 }, { speed: 1.15 })).toBe(false);
    expect(sameOptions(c, { speed: 1.07 }, { speed: 1.05 })).toBe(true);
  });
});

describe("the preview answer", () => {
  const ok = { preview_id: "9f1c0e2a7b44d3a1", cached: false, voice_id: "te-bhavani", engine: "cartesia", script: [{ who: "assistant", text: "Namaste", spoken: true, part: "opening" }, { who: "caller", text: "Yes", spoken: false }], applied: { speed: 1.1 }, not_applied: [], audio: { mime: "audio/wav", base64: wav, seconds: 19.4 }, chars: 286 };
  it("reads the sample: id, cached, the lines (a caller's line is text only), what was applied and the one audio file", () => {
    const p = parsePreview(ok)!;
    expect(p).toMatchObject({ previewId: "9f1c0e2a7b44d3a1", cached: false, voiceId: "te-bhavani", mime: "audio/wav", seconds: 19.4, applied: { speed: 1.1 }, notApplied: [] });
    expect(p.script).toEqual([{ who: "assistant", text: "Namaste", spoken: true }, { who: "caller", text: "Yes", spoken: false }]);
  });
  it("not the contract = null: no id, no audio, a non-audio type, a non-base64 body, an absurd size", () => {
    for (const bad of [null, {}, { ...ok, preview_id: "ZZ" }, { ...ok, audio: undefined }, { ...ok, audio: { mime: "text/html", base64: wav, seconds: 1 } }, { ...ok, audio: { mime: "audio/wav", base64: "not base64 !!", seconds: 1 } }, { ...ok, audio: { mime: "audio/wav", base64: "A".repeat(6_000_001), seconds: 1 } }]) expect(parsePreview(bad)).toBeNull();
  });
  it("a control the engine could not do is listed, never hidden", () => {
    expect(parsePreview({ ...ok, not_applied: ["pitch"] })!.notApplied).toEqual(["pitch"]);
  });
});
