/**
 * Voice options beside each voice (C1, docs/contracts/voice-options-preview.md, 2 Dec 2026). Pure functions only: the page, the actions and the browser part all read the contract the same way.
 * A control is drawn ONLY when it is a key of the voice's `controls`; a control the voice does not have is never sent (the API refuses it with 422, never ignores it).
 */
import { parseBackground } from "@/lib/browser-voice/background";

import type { Picker, PickerVoice } from "./types";

export const NUMBER_CONTROLS = ["speed", "volume", "pitch", "variation"] as const;
export type NumberControl = (typeof NUMBER_CONTROLS)[number];
export const ADDRESSES = ["auto", "andi", "sir", "madam"] as const;
export type Address = (typeof ADDRESSES)[number];
export const STYLES = ["auto", "friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident"] as const;
export type OptionStyle = (typeof STYLES)[number];

export type NumberRange = { min: number; max: number; step: number; default: number; /** C1's fixed button steps for this control (`steps: [{id, label, value}]`; value null = Normal). Absent = the web's own table (STEPS). */ steps?: Step[] };
export type Controls = { speed?: NumberRange; volume?: NumberRange; pitch?: NumberRange; variation?: NumberRange; address?: readonly Address[]; style?: readonly OptionStyle[] };
/** What the person has set. A missing key = the voice's own value (`null` is the same and is what is sent). */
export type Options = { speed?: number | null; volume?: number | null; pitch?: number | null; variation?: number | null; address?: Address | null; style?: OptionStyle | null };

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const num = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

function range(v: unknown): NumberRange | null {
  if (!isRecord(v) || !num(v.min) || !num(v.max) || !num(v.step) || !num(v.default) || v.step <= 0 || v.min >= v.max || v.default < v.min || v.default > v.max) return null;
  const lo = v.min;
  const hi = v.max;
  const steps = Array.isArray(v.steps)
    ? v.steps.flatMap((x): Step[] => (isRecord(x) && typeof x.id === "string" && /^[a-z_]{2,20}$/.test(x.id) && (x.value === null || (num(x.value) && x.value >= lo - 1e-9 && x.value <= hi + 1e-9)) ? [{ id: x.id, value: x.value as number | null, ...(typeof x.label === "string" && x.label.length <= 30 ? { label: x.label } : {}) }] : []))
    : [];
  return { min: v.min, max: v.max, step: v.step, default: v.default, ...(steps.length >= 2 && steps.some((x) => x.value === null) ? { steps } : {}) };
}

/** The controls of one voice item (its `controls`); null = the voice has none (the API has the switch off, or an older API): no "Adjust" button. */
export function parseControls(v: unknown): Controls | null {
  if (!isRecord(v)) return null;
  const out: Controls = {};
  for (const k of NUMBER_CONTROLS) {
    if (v[k] === undefined) continue;
    const r = range(v[k]);
    if (r) out[k] = r;
  }
  if (Array.isArray(v.address)) {
    const a = v.address.filter((x): x is Address => (ADDRESSES as readonly unknown[]).includes(x));
    if (a.length > 1) out.address = a;
  }
  if (Array.isArray(v.style)) {
    const s = v.style.filter((x): x is OptionStyle => (STYLES as readonly unknown[]).includes(x));
    if (s.length > 1) out.style = s;
  }
  return Object.keys(out).length > 0 ? out : null;
}

/** The controls this voice does NOT have, for the words "This voice has no pitch setting." Only the four numbers are named (a language without an address word says nothing about it). */
export function parseNoControls(v: unknown): NumberControl[] {
  return Array.isArray(v) ? v.filter((x): x is NumberControl => (NUMBER_CONTROLS as readonly unknown[]).includes(x)) : [];
}

/** What C1's voice list adds to a voice item (voice-options-preview.md, section 2): the controls THIS voice has (a control is drawn only if it is a key), the four numbers it does not have, and what the workspace saved for it. Absent = the switch is off or an older API: no "Adjust" button. Kept here, not in types.ts, so the shared bundle is not touched. */
export type VoiceOptionsFields = { controls?: Controls | null; noControls?: NumberControl[]; savedOptions?: Options | null; /** the ready-made style and loudness the workspace saved for this voice (voice-styles-ui.md) */ savedStyle?: string; savedLoudness?: string; /** `sample_voice`: one of the voices of the approved website samples; shown first */ sampleVoice?: boolean };
/** The ready-made styles and loudness steps the voice list carries when C1's switch is on; the words are the API's own, in four languages. */
export type NamedChoice = { id: string; label: Partial<Record<string, string>>; blurb: Partial<Record<string, string>>; isDefault: boolean };
export type VoiceStyles = { styles: NamedChoice[]; loudness: NamedChoice[] };
export type OptionVoice = PickerVoice & VoiceOptionsFields;
/** A quick preset (Calm, Warm, Quick): it only FILLS the controls. The list is empty until the owner has approved each by ear; the names are data. */
export type OptionPreset = { id: string; name: string; /** the same numbers for every voice (older shape) */ options?: Options; /** C1's shape: the numbers for each provider (`options.cartesia`, `options.sarvam`); a key that is absent = Normal */ byProvider?: Partial<Record<"cartesia" | "sarvam", Options>> };
export type OptionsPicker = Picker & { optionPresets?: OptionPreset[]; voiceStyles?: VoiceStyles };

/** What the workspace saved for one voice (`saved_options`), or null. Anything outside its range is dropped (the screen never starts from a value it could not send). */
export function parseSavedOptions(v: unknown, controls: Controls | null): Options | null {
  if (!isRecord(v) || !controls) return null;
  const out: Options = {};
  for (const k of NUMBER_CONTROLS) {
    const r = controls[k];
    const x = v[k];
    if (r && num(x) && x >= r.min - 1e-9 && x <= r.max + 1e-9) out[k] = snap(x, r);
  }
  if (controls.address && (ADDRESSES as readonly unknown[]).includes(v.address) && controls.address.includes(v.address as Address)) out.address = v.address as Address;
  if (controls.style && (STYLES as readonly unknown[]).includes(v.style) && controls.style.includes(v.style as OptionStyle)) out.style = v.style as OptionStyle;
  return Object.keys(out).length > 0 ? out : null;
}

/** A number rounded to the control's step (1.07 becomes 1.05) and kept inside its range, without float noise (1.1, not 1.1000000000000001). */
export function snap(x: number, r: NumberRange): number {
  const stepped = Math.round((x - r.min) / r.step) * r.step + r.min;
  const decimals = (String(r.step).split(".")[1] ?? "").length;
  return Number(Math.min(r.max, Math.max(r.min, stepped)).toFixed(decimals));
}

/** The request body of `POST /voices/options-preview`: ALL current values in one request. A control the voice does not have is never in it; a control at "voice's own" is null. */
export function previewBody(language: string, voiceId: string, controls: Controls, o: Options): Record<string, unknown> {
  const body: Record<string, unknown> = { language, voice_id: voiceId };
  for (const k of NUMBER_CONTROLS) {
    const r = controls[k];
    if (!r) continue;
    const x = o[k];
    body[k] = num(x) ? snap(x, r) : null;
  }
  if (controls.address) body.address = o.address && controls.address.includes(o.address) ? o.address : null;
  if (controls.style) body.style = o.style && controls.style.includes(o.style) ? o.style : null;
  return body;
}

/** The same, for a SAVE (`PUT /voices` `options`): the same values as the preview, every one of them savable (owner, 2 Dec 2026: sir and madam too). */
export function saveOptions(controls: Controls, o: Options): Record<string, unknown> {
  const body = previewBody("x", "x", controls, o);
  delete body.language;
  delete body.voice_id;
  return body;
}

/** Same values (after snapping)? Used to tell whether what is on the screen is what was last heard. */
export function sameOptions(controls: Controls, a: Options, b: Options): boolean {
  return JSON.stringify(previewBody("x", "x", controls, a)) === JSON.stringify(previewBody("x", "x", controls, b));
}

export type ScriptLine = { who: "assistant" | "caller"; text: string; spoken: boolean };
/** The phone line's band, as the API gives it, for the background loop the browser mixes under a sample (the sample's own audio is already filtered). */
export type PhoneBand = { highpassHz: number; lowpassHz: number; q: number; makeupGain: number };
export type PreviewBed = { name: string; gain: number; speakingGain: number; band: PhoneBand | null };
export type OptionsPreview = { bed?: PreviewBed | null; previewId: string; cached: boolean; voiceId: string; script: ScriptLine[]; applied: Record<string, unknown>; notApplied: string[]; mime: string; base64: string; seconds: number };

/** `background` of a preview answer: the loop's name and gains (read like a practice call's), and the phone band it is played through. */
function parseBed(v: unknown): PreviewBed | null {
  const loop = parseBackground(v);
  if (!loop || !isRecord(v)) return null;
  const b = v.phone_band;
  const band = isRecord(b) && num(b.highpass_hz) && b.highpass_hz > 20 && b.highpass_hz < 2000 && num(b.lowpass_hz) && b.lowpass_hz > 1000 && b.lowpass_hz < 20000 && num(b.q) && b.q > 0.1 && b.q < 5 && num(b.makeup_gain) && b.makeup_gain > 0 && b.makeup_gain <= 4 ? { highpassHz: b.highpass_hz, lowpassHz: b.lowpass_hz, q: b.q, makeupGain: b.makeup_gain } : null;
  return { ...loop, band };
}

/** The answer of the preview: null when it is not the contract (never half-drawn). The audio must be a short, audio/ file. */
export function parsePreview(v: unknown): OptionsPreview | null {
  if (!isRecord(v) || typeof v.preview_id !== "string" || !/^[0-9a-f]{8,64}$/.test(v.preview_id) || !isRecord(v.audio) || typeof v.audio.base64 !== "string" || v.audio.base64.length < 16 || v.audio.base64.length > 6_000_000) return null;
  const mime = typeof v.audio.mime === "string" ? v.audio.mime : "";
  if (!/^audio\/(wav|x-wav|mpeg|ogg|mp4|webm)$/.test(mime) || !/^[A-Za-z0-9+/=]+$/.test(v.audio.base64)) return null;
  const script = Array.isArray(v.script)
    ? v.script.flatMap((x) => (isRecord(x) && (x.who === "assistant" || x.who === "caller") && typeof x.text === "string" && x.text.trim() !== "" ? [{ who: x.who as "assistant" | "caller", text: x.text.slice(0, 600), spoken: x.spoken === true }] : [])).slice(0, 12)
    : [];
  const bed = parseBed(v.background);
  return {
    ...(bed ? { bed } : {}),
    previewId: v.preview_id,
    cached: v.cached === true,
    voiceId: typeof v.voice_id === "string" ? v.voice_id : "",
    script,
    applied: isRecord(v.applied) ? v.applied : {},
    notApplied: Array.isArray(v.not_applied) ? v.not_applied.filter((x): x is string => typeof x === "string").slice(0, 8) : [],
    mime,
    base64: v.audio.base64,
    seconds: num(v.audio.seconds) && v.audio.seconds > 0 && v.audio.seconds < 120 ? v.audio.seconds : 0,
  };
}

/** What a server action lets through from the browser (it is not trusted): only the six known keys, numbers that are finite and small, words from the two lists. The API checks the rest (422 for a control the voice does not have or a number out of range). */
export function cleanOptions(raw: unknown): Record<string, unknown> | null {
  if (!isRecord(raw)) return null;
  const out: Record<string, unknown> = {};
  for (const k of NUMBER_CONTROLS) {
    const x = raw[k];
    if (x === undefined) continue;
    if (x === null) out[k] = null;
    else if (num(x) && Math.abs(x) <= 10) out[k] = x;
    else return null;
  }
  if (raw.address !== undefined) {
    if (raw.address === null || (ADDRESSES as readonly unknown[]).includes(raw.address)) out.address = raw.address;
    else return null;
  }
  if (raw.style !== undefined) {
    if (raw.style === null || (STYLES as readonly unknown[]).includes(raw.style)) out.style = raw.style;
    else return null;
  }
  // the ready-made choices (voice-styles-ui.md): closed words and one small whole number; the API refuses a word it does not know
  for (const [k, pattern] of [["voice_style", /^[a-z_]{2,20}$/], ["loudness", /^[a-z_]{2,8}$/], ["background", /^[a-z_]{2,20}$/]] as const) {
    const x = raw[k];
    if (x === undefined) continue;
    if (typeof x !== "string" || !pattern.test(x)) return null;
    out[k] = x;
  }
  const db = raw.background_volume_db;
  if (db !== undefined) {
    if (!Number.isInteger(db) || (db as number) < -80 || (db as number) > 0) return null;
    out.background_volume_db = db;
  }
  return out;
}

/**
 * The FIXED button steps of the Adjust panel (owner, 2 Dec 2026: buttons, not sliders). Every number is on the API's own rounding grid (speed 0.05, volume 0.1, pitch 0.05, variation 0.05), so nothing is rounded and the same
 * choices give the same sound, which the preview cache answers for free. `null` = "Normal" = the voice's own value (never a number). A step is drawn only when its number is inside the voice's range.
 */
export type Step = { id: string; value: number | null; label?: string };
export const STEPS: Record<NumberControl, readonly Step[]> = {
  speed: [{ id: "slow", value: 0.85 }, { id: "slower", value: 0.9 }, { id: "normal", value: null }, { id: "faster", value: 1.1 }, { id: "fast", value: 1.2 }],
  volume: [{ id: "softer", value: 0.8 }, { id: "normal", value: null }, { id: "louder", value: 1.2 }],
  pitch: [{ id: "lower", value: -0.15 }, { id: "normal", value: null }, { id: "higher", value: 0.15 }],
  variation: [{ id: "calmer", value: 0.4 }, { id: "normal", value: null }, { id: "livelier", value: 0.7 }],
};
/** The steps this voice can take (a number outside its min/max is left out). */
export const stepsFor = (k: NumberControl, r: NumberRange): Step[] => (r.steps ?? STEPS[k]).filter((s) => s.value === null || (s.value >= r.min - 1e-9 && s.value <= r.max + 1e-9));
/** The word of a step: ids as C1 names them (owner's names: slow / slower / normal / faster / fast run from 0.85 to 1.20, so "slow" is the slowest). A step the web has no word for keeps the API's own English label. */
export const STEP_WORD: Record<string, string> = { slow: "vo.step.slowest", slower: "vo.step.slow", normal: "vo.step.normal", faster: "vo.step.fast", fast: "vo.step.fastest", softer: "vo.step.softer", louder: "vo.step.louder", lower: "vo.step.lower", higher: "vo.step.higher", calmer: "vo.step.calmer", livelier: "vo.step.livelier" };
/** Which step shows as chosen for a value: none set (or the voice's own) = Normal; a number = the nearest step (an old saved 1.05 shows as the nearest button, never as nothing). */
export function stepOf(k: NumberControl, r: NumberRange, value: number | null | undefined): string {
  const steps = stepsFor(k, r);
  if (value === null || value === undefined) return "normal";
  let best = steps[0];
  let gap = Infinity;
  for (const s of steps) {
    const d = Math.abs((s.value ?? r.default) - value);
    if (d < gap) (best = s), (gap = d);
  }
  return best.id;
}
