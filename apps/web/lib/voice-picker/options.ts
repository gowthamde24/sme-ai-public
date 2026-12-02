/**
 * Voice options beside each voice (C1, docs/contracts/voice-options-preview.md, 2 Dec 2026). Pure functions only: the page, the actions and the browser part all read the contract the same way.
 * A control is drawn ONLY when it is a key of the voice's `controls`; a control the voice does not have is never sent (the API refuses it with 422, never ignores it).
 */
import type { Picker, PickerVoice } from "./types";

export const NUMBER_CONTROLS = ["speed", "volume", "pitch", "variation"] as const;
export type NumberControl = (typeof NUMBER_CONTROLS)[number];
export const ADDRESSES = ["auto", "andi", "sir", "madam"] as const;
export type Address = (typeof ADDRESSES)[number];
export const STYLES = ["auto", "friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident"] as const;
export type OptionStyle = (typeof STYLES)[number];

export type NumberRange = { min: number; max: number; step: number; default: number };
export type Controls = { speed?: NumberRange; volume?: NumberRange; pitch?: NumberRange; variation?: NumberRange; address?: readonly Address[]; style?: readonly OptionStyle[] };
/** What the person has set. A missing key = the voice's own value (`null` is the same and is what is sent). */
export type Options = { speed?: number | null; volume?: number | null; pitch?: number | null; variation?: number | null; address?: Address | null; style?: OptionStyle | null };

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const num = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

function range(v: unknown): NumberRange | null {
  if (!isRecord(v) || !num(v.min) || !num(v.max) || !num(v.step) || !num(v.default) || v.step <= 0 || v.min >= v.max || v.default < v.min || v.default > v.max) return null;
  return { min: v.min, max: v.max, step: v.step, default: v.default };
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
export type VoiceOptionsFields = { controls?: Controls | null; noControls?: NumberControl[]; savedOptions?: Options | null };
export type OptionVoice = PickerVoice & VoiceOptionsFields;
/** A quick preset (Calm, Warm, Quick): it only FILLS the controls. The list is empty until the owner has approved each by ear; the names are data. */
export type OptionPreset = { id: string; name: string; options: Options };
export type OptionsPicker = Picker & { optionPresets?: OptionPreset[] };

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

/** The same, for a SAVE (`PUT /voices` `options`): `sir` and `madam` are listen-only (422 `address_not_saveable`), so they are not sent as saved; the screen says so beside them. */
export function saveOptions(controls: Controls, o: Options): Record<string, unknown> {
  const body = previewBody("x", "x", controls, o);
  delete body.language;
  delete body.voice_id;
  return body;
}
export const LISTEN_ONLY: readonly Address[] = ["sir", "madam"];
export const isListenOnly = (a: Address | null | undefined): boolean => a === "sir" || a === "madam";

/** Same values (after snapping)? Used to tell whether what is on the screen is what was last heard. */
export function sameOptions(controls: Controls, a: Options, b: Options): boolean {
  return JSON.stringify(previewBody("x", "x", controls, a)) === JSON.stringify(previewBody("x", "x", controls, b));
}

export type ScriptLine = { who: "assistant" | "caller"; text: string; spoken: boolean };
export type OptionsPreview = { previewId: string; cached: boolean; voiceId: string; script: ScriptLine[]; applied: Record<string, unknown>; notApplied: string[]; mime: string; base64: string; seconds: number };

/** The answer of the preview: null when it is not the contract (never half-drawn). The audio must be a short, audio/ file. */
export function parsePreview(v: unknown): OptionsPreview | null {
  if (!isRecord(v) || typeof v.preview_id !== "string" || !/^[0-9a-f]{8,64}$/.test(v.preview_id) || !isRecord(v.audio) || typeof v.audio.base64 !== "string" || v.audio.base64.length < 16 || v.audio.base64.length > 6_000_000) return null;
  const mime = typeof v.audio.mime === "string" ? v.audio.mime : "";
  if (!/^audio\/(wav|x-wav|mpeg|ogg|mp4|webm)$/.test(mime) || !/^[A-Za-z0-9+/=]+$/.test(v.audio.base64)) return null;
  const script = Array.isArray(v.script)
    ? v.script.flatMap((x) => (isRecord(x) && (x.who === "assistant" || x.who === "caller") && typeof x.text === "string" && x.text.trim() !== "" ? [{ who: x.who as "assistant" | "caller", text: x.text.slice(0, 600), spoken: x.spoken === true }] : [])).slice(0, 12)
    : [];
  return {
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
  return out;
}
