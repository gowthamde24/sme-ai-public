import { act, cleanup, fireEvent, render, waitFor, within } from "@testing-library/react";
import * as React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

import { wordsFor } from "@/i18n/app-words";
import { CALL_LANG_NAMES } from "@/lib/assistant/types";
import { playBed } from "@/lib/talk-training/bed-player";
import { cleanOptions, parsePreview, type OptionsPreview, type VoiceStyles } from "@/lib/voice-picker/options";
import { MOCK_VOICES } from "@/lib/voice-picker/types";
import { parseWithOptions } from "@/lib/voice-picker/with-options";

import { VoiceCard } from "./VoiceCard";
import VoiceStyleBlock from "./VoiceStyleBlock";

const W = wordsFor("en", ["vc.", "vo."], ["vt.play", "vt.stop", "vt.voice"]);
const WAV = btoa("RIFF....WAVEfmt ");
const choice = (id: string, label: string, isDefault = false, blurb = "") => ({ id, label: { en: label, te: `te-${label}` }, blurb: blurb ? { en: blurb } : {}, isDefault });
const CHOICES: VoiceStyles = {
  styles: [choice("flat", "Flat", true, "Plain and even."), choice("calm", "Calm"), choice("warm", "Warm"), choice("energetic", "Energetic"), choice("clear", "Clear")],
  loudness: [choice("soft", "Softer"), choice("normal", "Normal", true), choice("loud", "Louder")],
};
const preview = (over: Partial<OptionsPreview> = {}): OptionsPreview => ({ previewId: "9f1c0e2a7b44d3a1", cached: false, voiceId: "te-ramya", script: [], applied: {}, notApplied: [], mime: "audio/wav", base64: WAV, seconds: 12, ...over });
const press = async (el: Element) => act(async () => void fireEvent.click(el));
const q = (s: string) => document.querySelector(s) as HTMLElement;
const row = (part: string) => within(q(`[data-row="${part}"]`));

beforeEach(() => {
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:sample", revokeObjectURL: () => undefined }));
  Object.defineProperty(HTMLMediaElement.prototype, "play", { configurable: true, value: vi.fn(async () => undefined) });
  Object.defineProperty(HTMLMediaElement.prototype, "pause", { configurable: true, value: vi.fn() });
});
afterEach(() => {
  cleanup();
  refresh.mockReset();
  vi.unstubAllGlobals();
});

describe("what the web reads and sends (voice-styles-ui.md)", () => {
  const body = (over: Record<string, unknown> = {}) => ({
    gender: "female",
    languages: [{ language: "te", default_id: "te-ramya", chosen_id: null, active_id: "te-ramya", voices: [{ id: "te-ramya", name: "Ramya", label: "Warm", gender: "female", tags: ["warm"], recommended: true, default: true, chosen: false, sample_url: null, saved_options: { voice_style: "calm", loudness: "loud" } }] }],
    ...over,
  });
  it("reads the styles, the loudness steps and what a voice has saved; without `voice_styles` there is nothing new", () => {
    const wire = (c: VoiceStyles["styles"][number]) => ({ id: c.id, label: c.label, blurb: c.blurb, default: c.isDefault });
    const on = parseWithOptions(body({ voice_styles: CHOICES.styles.map(wire), loudness: CHOICES.loudness.map(wire) }))!;
    expect(on.voiceStyles?.styles.map((x) => x.id)).toEqual(["flat", "calm", "warm", "energetic", "clear"]);
    expect(on.voiceStyles?.loudness.map((x) => x.id)).toEqual(["soft", "normal", "loud"]);
    expect(on.voices[0]).toMatchObject({ savedStyle: "calm", savedLoudness: "loud" });
    expect(parseWithOptions(body())!.voiceStyles).toBeUndefined();
  });
  it("lets the two words, the place and its level through, and nothing odd", () => {
    expect(cleanOptions({ voice_style: "calm", loudness: "loud", background: "shop", background_volume_db: -29 })).toEqual({ voice_style: "calm", loudness: "loud", background: "shop", background_volume_db: -29 });
    for (const bad of [{ voice_style: "Calm!" }, { loudness: 3 }, { background: "../x" }, { background_volume_db: 5 }, { background_volume_db: -29.5 }]) expect(cleanOptions(bad)).toBeNull();
  });
  it("reads the preview's background loop and the phone band it plays through; an odd band is left out", () => {
    const answer = (band: unknown) => ({ preview_id: "9f1c0e2a7b44d3a1", audio: { base64: WAV.repeat(2), mime: "audio/wav", seconds: 9 }, background: { id: "shop", url: "/v1/background-samples/shop.mp3", gain_db: -29, speaking_gain_db: -38, phone_band: band } });
    const bed = parsePreview(answer({ highpass_hz: 280, lowpass_hz: 3400, q: 0.7071, makeup_gain: 1.364 }))!.bed!;
    expect(bed.name).toBe("shop");
    expect(bed.band).toEqual({ highpassHz: 280, lowpassHz: 3400, q: 0.7071, makeupGain: 1.364 });
    expect(parsePreview(answer({ highpass_hz: "280" }))!.bed!.band).toBeNull();
    expect(parsePreview({ preview_id: "9f1c0e2a7b44d3a1", audio: { base64: WAV.repeat(2), mime: "audio/wav" } })!.bed).toBeUndefined();
  });
  it("plays the loop through high-pass, low-pass, make-up gain and a limiter, with Q given in decibels as Web Audio reads it", async () => {
    const made: string[] = [];
    const node = (kind: string) => ({ kind, type: "", frequency: { value: 0 }, Q: { value: 0 }, gain: { value: 0 }, threshold: { value: 0 }, ratio: { value: 0 }, attack: { value: 0 }, buffer: null, loop: false, start: vi.fn(), stop: vi.fn(), connect: vi.fn((to: { kind?: string }) => made.push(`${kind}>${to.kind ?? "out"}`)) });
    const filters: ReturnType<typeof node>[] = [];
    const context = { resume: vi.fn(), close: vi.fn(), destination: {}, decodeAudioData: vi.fn(async () => ({})), createGain: () => node("gain"), createBufferSource: () => node("source"), createBiquadFilter: () => (filters.push(node("filter")), filters[filters.length - 1]), createDynamicsCompressor: () => node("limit") };
    const read = vi.fn(async () => new Response(new ArrayBuffer(8)));
    await playBed(context as never, "/loop", -30, read as never, { highpassHz: 280, lowpassHz: 3400, q: 0.7071, makeupGain: 1.364 });
    expect(made).toEqual(["source>gain", "gain>filter", "filter>filter", "filter>gain", "gain>limit", "limit>out"]);
    expect(filters.map((f) => [f.type, f.frequency.value])).toEqual([["highpass", 280], ["lowpass", 3400]]);
    expect(filters[0].Q.value).toBeCloseTo(-3.01, 1);
  });
});

describe("How a voice speaks: style, loudness, Hear it, Use", () => {
  const mount = (over: Partial<React.ComponentProps<typeof VoiceStyleBlock>> = {}) => {
    const hear = vi.fn(async (_o: Record<string, unknown>) => ({ ok: true as const, preview: preview() }));
    const use = vi.fn(async (_o: Record<string, unknown>, _h: string) => ({ ok: true as const }));
    render(<VoiceStyleBlock words={W} uiLang="en" voice={{ id: "te-ramya", name: "Ramya" }} choices={CHOICES} saved={{}} background={{ id: "shop", db: -29 }} ask={null} changed={() => undefined} hear={hear} use={use} make={() => null} {...over} />);
    return { hear, use };
  };
  it("starts on the default style and loudness, says it is the phone sound, and sends only the words and the place (never a pace or a pitch)", async () => {
    const { hear } = mount();
    expect(row("style").getByRole("radio", { checked: true })).toHaveTextContent("Flat");
    expect(row("loudness").getByRole("radio", { checked: true })).toHaveTextContent("Normal");
    expect(q('[data-part="vc-style"]')).toHaveTextContent("This is how callers hear it on the phone.");
    expect(q('[data-part="vc-style-blurb"]')).toHaveTextContent("Plain and even.");
    expect(hear).not.toHaveBeenCalled(); // nothing is made before a press
    await press(q('[data-part="vc-style-hear"]'));
    expect(hear).toHaveBeenCalledWith({ voice_style: "flat", loudness: "normal", background: "shop", background_volume_db: -29 });
    expect(q("audio")).toHaveAttribute("src", "blob:sample");
  });
  it("Use saves exactly what was heard; a change asks to hear it again", async () => {
    const { use } = mount({ saved: { style: "calm", loudness: "loud" } });
    const useBtn = () => q('[data-part="vc-style-use"]') as HTMLButtonElement;
    expect(useBtn()).toBeDisabled();
    await press(q('[data-part="vc-style-hear"]'));
    await press(useBtn());
    expect(use).toHaveBeenCalledWith({ voice_style: "calm", loudness: "loud" }, "9f1c0e2a7b44d3a1");
    expect(q('[data-part="vc-style-saved"]')).toBeInTheDocument();
    await press(row("style").getByRole("radio", { name: "Warm" }));
    expect(useBtn()).toBeDisabled();
    expect(q('[data-part="vc-style-saved"]')).toBeNull();
  });
  it("a refusal is said in plain words", async () => {
    mount({ hear: vi.fn(async () => ({ ok: false as const, error: "rate" })) });
    await press(q('[data-part="vc-style-hear"]'));
    expect(q('[data-part="vc-style-error"]').textContent).not.toBe("");
  });
});

describe("the voice list with ready-made styles", () => {
  const ramya = MOCK_VOICES.find((v) => v.id === "te-ramya")!;
  const voices = [ramya, { ...ramya, id: "te-ramya_call1", name: "Meena", tuned: true, isDefault: false }];
  const picker = (voiceStyles?: VoiceStyles, list = voices) => ({ voiceStyles, voices: list, choices: {}, active: { te: "te-ramya" }, gender: "female" as const, fake: false });
  const choose = vi.fn(async () => ({ ok: true as const }));
  const use = vi.fn(async () => ({ ok: true as const }));
  const card = (voiceStyles: VoiceStyles | undefined, list = voices, hear = vi.fn(async (..._a: unknown[]) => ({ ok: true as const, preview: preview() }))) => {
    render(<VoiceCard words={W} uiLang="en" picker={picker(voiceStyles, list)} languages={["te"]} first="te" langNames={CALL_LANG_NAMES} endpoint="/x" choose={choose} hear={null} adjust={{ hear: hear as never, use }} speaks={null} examples={{}} draftLangs={[]} toneExample={null} canEdit securityHref="/s" testCallHref={null} open />);
    return hear;
  };
  const order = () => [...document.querySelectorAll("[data-voice-rows], [data-part='vc-voice-rows'] [data-voice]")].map((x) => x.getAttribute("data-voice"));
  it("puts the tuned voice first, and its Play is the phone-line preview of THAT voice with the chosen style", async () => {
    const hear = card(CHOICES);
    expect(order()).toEqual(["te-ramya_call1", "te-ramya"]);
    await waitFor(() => expect(q('[data-part="vc-style"]')).toBeInTheDocument());
    await press(q('[data-play="te-ramya_call1"]'));
    await waitFor(() => expect(hear).toHaveBeenCalledWith("te", "te-ramya_call1", { voice_style: "flat", loudness: "normal" }));
    expect(q('[data-part="vc-style"]')).toHaveAttribute("data-voice", "te-ramya_call1");
    expect(document.querySelector("[data-adjust]")).toBeNull();
  });
  it("the voices of the website samples lead; the others wait under See all", () => {
    card(CHOICES, [ramya, { ...ramya, id: "te-esha", name: "Esha", isDefault: false, recommended: false, sampleVoice: true } as typeof ramya]);
    expect(order()).toEqual(["te-esha", "te-ramya"]); // the one in use stays in view
    expect(document.querySelector('[data-part="vc-see-all"]')).toBeNull();
  });
  it("the radio saves a voice just heard WITH what was heard; one not heard is a plain choice", async () => {
    choose.mockClear();
    use.mockClear();
    card(CHOICES);
    await waitFor(() => expect(q('[data-part="vc-style"]')).toBeInTheDocument());
    await press(q('[data-play="te-ramya_call1"]'));
    await waitFor(() => expect(document.querySelector('[data-part="vc-style-sample"]')).not.toBeNull());
    await press(q('input[value="te-ramya_call1"]'));
    expect(use).toHaveBeenCalledWith("te", "te-ramya_call1", { voice_style: "flat", loudness: "normal" }, "9f1c0e2a7b44d3a1");
    expect(choose).not.toHaveBeenCalled();
  });
  it("each voice starts from its own two choices: what was picked for one is not carried to the next", async () => {
    const hear = card(CHOICES);
    await waitFor(() => expect(q('[data-part="vc-style"]')).toBeInTheDocument());
    await press(q('[data-play="te-ramya_call1"]'));
    await waitFor(() => expect(hear).toHaveBeenCalledTimes(1));
    await press(q('[data-choice="calm"]'));
    await press(q('[data-play="te-ramya"]'));
    await waitFor(() => expect(hear).toHaveBeenLastCalledWith("te", "te-ramya", { voice_style: "flat", loudness: "normal" }));
    expect(q('[data-part="vc-style"]')).toHaveAttribute("data-voice", "te-ramya");
    expect(q('[data-choice="flat"]')).toHaveAttribute("aria-checked", "true");
  });
  it("after a chip is changed, the radio is a plain choice: the style heard before is not saved", async () => {
    choose.mockClear();
    use.mockClear();
    card(CHOICES);
    await waitFor(() => expect(q('[data-part="vc-style"]')).toBeInTheDocument());
    await press(q('[data-play="te-ramya_call1"]'));
    await waitFor(() => expect(document.querySelector('[data-part="vc-style-sample"]')).not.toBeNull());
    await press(q('[data-choice="calm"]'));
    await press(q('input[value="te-ramya_call1"]'));
    expect(choose).toHaveBeenCalledWith("te", "te-ramya_call1");
    expect(use).not.toHaveBeenCalled();
  });
  it("nothing plays by itself after changing the language and coming back", async () => {
    const hear = vi.fn(async (..._a: unknown[]) => ({ ok: true as const, preview: preview() }));
    const en = { ...ramya, id: "en-janvi", name: "Janvi", language: "en" as const };
    render(<VoiceCard words={W} uiLang="en" picker={{ ...picker(CHOICES, [...voices, en]), active: { te: "te-ramya", en: "en-janvi" } }} languages={["te", "en"]} first="te" langNames={CALL_LANG_NAMES} endpoint="/x" choose={choose} hear={null} adjust={{ hear: hear as never, use }} speaks={null} examples={{}} draftLangs={[]} toneExample={null} canEdit securityHref="/s" testCallHref={null} open />);
    await waitFor(() => expect(q('[data-part="vc-style"]')).toBeInTheDocument());
    await press(q('[data-play="te-ramya"]'));
    await waitFor(() => expect(hear).toHaveBeenCalledTimes(1));
    const lang = () => [...q('[data-part="vc-lang"]').querySelectorAll("button")];
    await press(lang()[1]);
    await press(lang()[0]);
    await waitFor(() => expect(q('[data-part="vc-style"]')).toHaveAttribute("data-voice", "te-ramya"));
    expect(hear).toHaveBeenCalledTimes(1);
  });
  it("without `voice_styles` the screen is as before: no block", () => {
    card(undefined);
    expect(document.querySelector('[data-part="vc-style"]')).toBeNull();
  });
});
