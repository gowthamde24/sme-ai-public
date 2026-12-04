import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { gainOfDb, playBed } from "@/lib/talk-training/bed-player";
import { parseBackground, parseBackgroundVolume, speaksProblem, speaksToApi, type BackgroundVolumeState } from "@/lib/talk-training/speaks";

import { BackgroundVolume } from "./BackgroundVolume";

const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("vc.") || k.startsWith("vt.")));
const VOLUME: BackgroundVolumeState = { value: -30, min: -42, max: -18, def: -30, saved: false };
const SAMPLE = "/v1/background-samples/shop.mp3";

/** A Web Audio context that records what was done with it. */
function fakeContext(over: { decode?: () => Promise<unknown> } = {}) {
  const log = { started: 0, stopped: 0, closed: 0, resumed: 0, gains: [] as number[] };
  const gain = { gain: { set value(v: number) { log.gains.push(v); } }, connect: vi.fn() };
  const source = { buffer: null as unknown, loop: false, connect: vi.fn(), start: () => { log.started += 1; }, stop: () => { log.stopped += 1; } };
  const context = { destination: {}, resume: async () => { log.resumed += 1; }, close: async () => { log.closed += 1; }, createGain: () => gain, createBufferSource: () => source, decodeAudioData: over.decode ?? (async () => ({ duration: 6 })) };
  return { context: context as never, log, source };
}
const fetched = vi.fn(async () => new Response(new Uint8Array([1, 2, 3]), { status: 200 }));

beforeEach(() => {
  window.history.replaceState(null, "", "/app/tenants/22222222-2222-4222-8222-222222222222/ai-team/training");
  fetched.mockClear();
  vi.stubGlobal("fetch", fetched);
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("the level the API sends", () => {
  it("is read only when it is whole decibels at or under 0 with room to move; anything else means no control", () => {
    const raw = { value_db: -30, min_db: -42, max_db: -18, default_db: -30, saved: true };
    expect(parseBackgroundVolume(raw)).toEqual({ value: -30, min: -42, max: -18, def: -30, saved: true });
    for (const bad of [null, undefined, {}, { ...raw, value_db: "-30" }, { ...raw, value_db: -30.5 }, { ...raw, max_db: 6 }, { ...raw, min_db: -18 }, { ...raw, value_db: -50 }, { ...raw, default_db: -10 }, { ...raw, min_db: -90 }]) expect(parseBackgroundVolume(bad), JSON.stringify(bad)).toBeNull();
    const background = { value: "shop", saved: true, options: [{ id: "shop", label: { en: "Shop" }, sample_url: SAMPLE }] };
    expect(parseBackground(background)).not.toHaveProperty("volume");
    expect(parseBackground({ ...background, volume: raw })?.volume?.value).toBe(-30);
  });
  it("is saved as background_volume_db, null for the usual level; only a whole number in range is sent on", () => {
    expect(speaksToApi({ backgroundVolume: -26 })).toEqual({ background_volume_db: -26 });
    expect(speaksToApi({ backgroundVolume: null })).toEqual({ background_volume_db: null });
    expect(speaksToApi({ background: "off" })).not.toHaveProperty("background_volume_db");
    expect(speaksProblem({ backgroundVolume: -26 })).toBeNull();
    for (const bad of [3, -81, -2.5, "-26", {}]) expect(speaksProblem({ backgroundVolume: bad }), String(bad)).toBe("background");
  });
});

describe("hearing the loop at a level", () => {
  it("plays it looped through a gain node at 10^(dB/20), changes it live, and closes everything on stop", async () => {
    const { context, log, source } = fakeContext();
    const player = await playBed(context, "/bed", -20);
    expect(log).toMatchObject({ resumed: 1, started: 1 });
    expect(source.loop).toBe(true);
    expect(log.gains[0]).toBeCloseTo(0.1, 6);
    player!.setLevel(-40);
    expect(log.gains[1]).toBeCloseTo(0.01, 6);
    player!.stop();
    expect(log).toMatchObject({ stopped: 1, closed: 1 });
    expect(gainOfDb(0)).toBe(1);
  });
  it("a file that cannot be fetched or read plays nothing and closes the context", async () => {
    for (const run of [() => playBed(fakeContext().context, "/bed", -20, async () => new Response("", { status: 404 })), () => playBed(fakeContext({ decode: async () => { throw new Error("bad"); } }).context, "/bed", -20)]) expect(await run()).toBeNull();
  });
});

describe("the control on the Voice card", () => {
  const draw = (over: Partial<React.ComponentProps<typeof BackgroundVolume>> = {}) => {
    const fake = fakeContext();
    const onSave = vi.fn();
    const make = vi.fn(() => fake.context);
    const view = render(<BackgroundVolume words={words} volume={VOLUME} sampleUrl={SAMPLE} canEdit saving={false} onSave={onSave} make={make} {...over} />);
    return { ...fake, onSave, make, view };
  };

  it("is a labelled native slider whose value is said in words; saving is offered only after a change", () => {
    const { onSave } = draw();
    const slider = screen.getByRole("slider", { name: "How loud the background is" });
    expect(slider).toHaveAttribute("type", "range");
    expect([slider.getAttribute("min"), slider.getAttribute("max"), (slider as HTMLInputElement).value]).toEqual(["-42", "-18", "-30"]);
    expect(slider).toHaveAttribute("aria-valuetext", "The usual level");
    const save = screen.getByRole("button", { name: "Save the level" });
    expect(save).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Back to the usual level" })).toBeNull();
    fireEvent.change(slider, { target: { value: "-34" } });
    expect(slider).toHaveAttribute("aria-valuetext", "4 dB quieter than usual");
    fireEvent.change(slider, { target: { value: "-25" } });
    expect(screen.getByText("5 dB louder than usual", { selector: "p" })).toBeInTheDocument();
    expect(onSave).not.toHaveBeenCalled();
    fireEvent.click(save);
    expect(onSave).toHaveBeenCalledWith(-25);
  });

  it("nothing is fetched or made before Play; Play uses this page's own address at the level on the slider, the slider changes it while it plays, and Stop closes it", async () => {
    const { make, log } = draw();
    expect(make).not.toHaveBeenCalled();
    expect(fetched).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Play" }));
    expect(make).toHaveBeenCalledTimes(1); // inside the tap
    await waitFor(() => expect(log.started).toBe(1));
    expect(fetched).toHaveBeenCalledWith("/app/tenants/22222222-2222-4222-8222-222222222222/background-bed?name=shop");
    expect(log.gains.at(-1)).toBeCloseTo(gainOfDb(-30), 8);
    fireEvent.change(screen.getByRole("slider"), { target: { value: "-18" } });
    expect(log.gains.at(-1)).toBeCloseTo(gainOfDb(-18), 8);
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    expect(log).toMatchObject({ stopped: 1, closed: 1 });
  });

  it("without Web Audio it says it cannot play, and never falls back to a sound at another level", async () => {
    draw({ make: () => null });
    fireEvent.click(screen.getByRole("button", { name: "Play" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("It could not be played here.");
    expect(fetched).not.toHaveBeenCalled();
  });

  it("leaving the page stops the sound; a saved level can go back to the usual one; someone who may not change it can still listen", async () => {
    const first = draw();
    fireEvent.click(screen.getByRole("button", { name: "Play" }));
    await waitFor(() => expect(first.log.started).toBe(1));
    first.view.unmount();
    expect(first.log).toMatchObject({ stopped: 1, closed: 1 });
    const saved = draw({ volume: { ...VOLUME, value: -24, saved: true } });
    fireEvent.click(screen.getByRole("button", { name: "Back to the usual level" }));
    expect(saved.onSave).toHaveBeenCalledWith(null);
    cleanup();
    draw({ canEdit: false });
    expect(screen.getByRole("slider")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Save the level" })).toBeNull();
    expect(screen.getByRole("button", { name: "Play" })).toBeEnabled();
  });
});
