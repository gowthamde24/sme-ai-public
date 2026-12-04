import { describe, expect, it } from "vitest";

import { parsePicker } from "./types";

const voice = (over: Record<string, unknown>) => ({ id: "te-ramya", name: "Ramya", label: "Warm", gender: "female", tags: ["warm"], recommended: true, default: true, chosen: false, provider: "cartesia", sample_url: "/v1/voice-samples/te-ramya.mp3", sample_ready: true, ...over });
const body = (...voices: unknown[]) => ({ gender: "female", languages: [{ language: "te", default_id: "te-ramya", chosen_id: null, active_id: "te-ramya", voices }] });

describe("tuned voices in the picker's answer (C1's tuned-voices.md)", () => {
  it("reads tuned, the plain voice it is made from, the server's note and the provider", () => {
    const p = parsePicker(body(voice({}), voice({ id: "te-ramya_call1", tuned: true, base_voice_id: "te-ramya", tuned_version: 1, tuned_note: "Tuned by Stack19 for phone calls", default: false })))!;
    const [plain, t] = p.voices;
    expect(plain.tuned).toBeUndefined();
    expect(plain.provider).toBe("cartesia");
    expect(t).toMatchObject({ id: "te-ramya_call1", tuned: true, baseVoiceId: "te-ramya", tunedNote: "Tuned by Stack19 for phone calls" });
  });
  it("an answer from before it (no fields) reads as before; a bad base id or provider is dropped, the voice stays", () => {
    const p = parsePicker(body(voice({ id: "te-ramya_call1", tuned: true, base_voice_id: "../x", tuned_note: 5, provider: "someone" })))!;
    expect(p.voices[0]).toMatchObject({ tuned: true, baseVoiceId: null, tunedNote: null });
    expect(p.voices[0].provider).toBeUndefined();
    expect("tuned" in parsePicker(body(voice({})))!.voices[0]).toBe(false);
  });
});
