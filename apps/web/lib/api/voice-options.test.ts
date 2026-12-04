import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ request: vi.fn() }));
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: (...a: unknown[]) => h.request(...a) }));

import { ApiContractError } from "./client";
import { postOptionsPreview, putVoiceWithOptions } from "./voice-options";

const T = "66666666-6666-4666-8666-666666666666";
const WAV = btoa("RIFF....WAVEfmt ");
const answer = { preview_id: "9f1c0e2a7b44d3a1", cached: false, voice_id: "te-ramya", script: [], applied: { speed: 1.1 }, not_applied: [], audio: { mime: "audio/wav", base64: WAV, seconds: 19.4 }, chars: 286 };
beforeEach(() => h.request.mockReset());

describe("voice options (C1's voice-options-preview.md)", () => {
  it("POST /voices/options-preview with the body as given; the answer is read by the contract", async () => {
    h.request.mockResolvedValue(answer);
    const out = await postOptionsPreview("tok", T, { language: "te", voice_id: "te-ramya", speed: 1.1, address: null });
    expect(out.previewId).toBe("9f1c0e2a7b44d3a1");
    expect(h.request).toHaveBeenCalledTimes(1);
    const [path, token, init] = h.request.mock.calls[0];
    expect(path).toBe(`/v1/tenants/${T}/ai-assistant/voices/options-preview`);
    expect(token).toBe("tok");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ language: "te", voice_id: "te-ramya", speed: 1.1, address: null });
  });
  it("an answer that is not the contract (no audio, a page of HTML as audio) is an error, never played", async () => {
    h.request.mockResolvedValue({ ...answer, audio: { mime: "text/html", base64: WAV, seconds: 1 } });
    await expect(postOptionsPreview("tok", T, { language: "te", voice_id: "te-ramya" })).rejects.toBeInstanceOf(ApiContractError);
  });
  it("a bad workspace id, language or voice id is refused before any request", async () => {
    await expect(postOptionsPreview("tok", "nope", { language: "te", voice_id: "te-ramya" })).rejects.toBeInstanceOf(ApiContractError);
    await expect(postOptionsPreview("tok", T, { language: "telugu", voice_id: "te-ramya" })).rejects.toBeInstanceOf(ApiContractError);
    await expect(postOptionsPreview("tok", T, { language: "te", voice_id: "../x" })).rejects.toBeInstanceOf(ApiContractError);
    expect(h.request).not.toHaveBeenCalled();
  });
  it("PUT /voices carries the voice, the options and `heard` in one body", async () => {
    h.request.mockResolvedValue({ gender: "female", languages: [] });
    await putVoiceWithOptions("tok", T, "te", "te-ramya", { speed: 1.1 }, "9f1c0e2a7b44d3a1");
    const [path, , init] = h.request.mock.calls[0];
    expect(path).toBe(`/v1/tenants/${T}/ai-assistant/voices`);
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body)).toEqual({ language: "te", voice_id: "te-ramya", options: { speed: 1.1 }, heard: "9f1c0e2a7b44d3a1" });
  });
  it("a heard id that is not an id is refused before any request", async () => {
    await expect(putVoiceWithOptions("tok", T, "te", "te-ramya", {}, "not an id")).rejects.toBeInstanceOf(ApiContractError);
    expect(h.request).not.toHaveBeenCalled();
  });
});
