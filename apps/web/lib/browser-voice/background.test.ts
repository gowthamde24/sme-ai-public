// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";

import { browserAudio } from "./audio-io";
import { backgroundAddress, parseBackground } from "./background";
import { parseServerMessage } from "./protocol";

const BG = { id: "quiet_office", url: "https://api.example.test/v1/background-samples/quiet_office.mp3", gain_db: -26, speaking_gain_db: -30 };
const T = "11111111-1111-4111-8111-111111111111";

describe("a practice call's background (C1's practice-call contract)", () => {
  it("takes only the API's own loops, with their two levels", () => {
    const got = parseBackground(BG);
    expect(got?.name).toBe("quiet_office");
    expect(got?.gain).toBeCloseTo(0.0501, 3);
    expect(got?.speakingGain).toBeCloseTo(0.0316, 3);
    expect(parseBackground({ ...BG, url: "/v1/background-samples/shop.mp3" })?.name).toBe("shop");
    for (const bad of [null, { ...BG, url: "https://evil.example/x.mp3" }, { ...BG, url: "/v1/background-samples/../secret.mp3" }, { ...BG, gain_db: 12 }, { ...BG, speaking_gain_db: "x" }]) expect(parseBackground(bad)).toBeNull();
  });
  it("comes with 'ready' (absent = off) and is fetched through our own address", () => {
    const ready = { type: "ready", session_id: "s", language: "te", limits: {} };
    expect(parseServerMessage(JSON.stringify({ ...ready, background: BG }))).toMatchObject({ type: "ready", background: { name: "quiet_office" } });
    expect(parseServerMessage(JSON.stringify(ready))).not.toHaveProperty("background");
    expect(backgroundAddress(`/app/tenants/${T}/calls`, "shop")).toBe(`/app/tenants/${T}/background-bed?name=shop`);
    expect(backgroundAddress("/landing", "shop")).toBeNull();
  });
});

describe("how the browser plays it", () => {
  afterEach(() => vi.unstubAllGlobals());
  type Node = { connectedTo: unknown[]; connect: (x: unknown) => void; disconnect: () => void };
  const node = (): Node => ({ connectedTo: [], connect(x) { this.connectedTo.push(x); }, disconnect: vi.fn() });
  function fakeContext() {
    const gains: (Node & { gain: { value: number; setTargetAtTime: ReturnType<typeof vi.fn>; cancelScheduledValues: ReturnType<typeof vi.fn> } })[] = [];
    const sources: (Node & { loop: boolean; buffer: unknown; start: ReturnType<typeof vi.fn>; stop: ReturnType<typeof vi.fn>; onended: (() => void) | null })[] = [];
    const destination = { id: "speaker" };
    const analysers: Node[] = [];
    class Ctx {
      currentTime = 0; sampleRate = 48000; destination = destination;
      resume = async () => undefined;
      close = async () => undefined;
      createMediaStreamSource = () => node();
      createAnalyser = () => { const a = { ...node(), fftSize: 0 }; analysers.push(a); return a; };
      createScriptProcessor = () => ({ ...node(), onaudioprocess: null });
      createGain = () => { const g = { ...node(), gain: { value: 1, setTargetAtTime: vi.fn(), cancelScheduledValues: vi.fn() } }; gains.push(g); return g; };
      createBufferSource = () => { const s = { ...node(), loop: false, buffer: null, start: vi.fn(), stop: vi.fn(), onended: null }; sources.push(s); return s; };
      createBuffer = (_c: number, n: number) => ({ duration: n / 24000, copyToChannel: () => undefined });
      decodeAudioData = async () => ({ duration: 12 });
    }
    return { Ctx, gains, sources, destination, analysers };
  }
  it("loops it straight to the speaker, softer while the voice plays, never as the voice, and stops it when the call ends", async () => {
    const f = fakeContext();
    vi.stubGlobal("AudioContext", f.Ctx);
    vi.stubGlobal("navigator", { mediaDevices: { getUserMedia: async () => ({ getTracks: () => [], getAudioTracks: () => [] }) } });
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, arrayBuffer: async () => new ArrayBuffer(8) })));
    const io = browserAudio();
    await io.startMic(() => undefined);
    io.background?.({ url: "/bed", gain: 0.05, speakingGain: 0.03 });
    await new Promise((r) => setTimeout(r, 0));
    const bed = f.sources[0];
    const bedGain = f.gains.at(-1)!;
    expect([bed.loop, bed.start.mock.calls.length, bedGain.gain.value]).toEqual([true, 1, 0.05]);
    expect(bedGain.connectedTo).toEqual([f.destination]); // not through the voice's meter
    expect(io.playing()).toBe(false);
    io.play(new Int16Array(240).fill(100).buffer);
    expect(bedGain.gain.setTargetAtTime).toHaveBeenLastCalledWith(0.03, 0, 0.05);
    expect(io.playing()).toBe(true);
    f.sources[1].onended?.();
    expect(bedGain.gain.setTargetAtTime).toHaveBeenLastCalledWith(0.05, 0, 0.05);
    io.close();
    expect(bed.stop).toHaveBeenCalled();
  });
  it("a loop that arrives after the call ended is never started, and one that cannot be fetched changes nothing", async () => {
    const f = fakeContext();
    vi.stubGlobal("AudioContext", f.Ctx);
    vi.stubGlobal("navigator", { mediaDevices: { getUserMedia: async () => ({ getTracks: () => [], getAudioTracks: () => [] }) } });
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, arrayBuffer: async () => new ArrayBuffer(8) })));
    const io = browserAudio();
    await io.startMic(() => undefined);
    io.background?.({ url: "/bed", gain: 0.05, speakingGain: 0.03 });
    io.close();
    await new Promise((r) => setTimeout(r, 0));
    expect(f.sources).toHaveLength(0);
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: false })));
    const two = browserAudio();
    await two.startMic(() => undefined);
    two.background?.({ url: "/bed", gain: 0.05, speakingGain: 0.03 });
    await new Promise((r) => setTimeout(r, 0));
    expect(f.sources).toHaveLength(0);
  });
});
