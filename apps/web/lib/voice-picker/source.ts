import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { getVoicePicker, putVoiceChoice, putVoiceGender } from "@/lib/api/voice-picker";
import { PreviewUnsupported, previewSpoken } from "@/lib/api/opening-line";
import { getToneExample } from "@/lib/api/voice-samples";
import { postOptionsPreview, putVoiceWithOptions } from "@/lib/api/voice-options";
import type { CallLang } from "@/lib/assistant/types";
import type { Preview } from "@/lib/opening-line/types";
import { readJar, writeJar } from "@/lib/mock/jar";
import { voicePickerScreens, voiceStyleScreens } from "@/lib/screens/flag";

import { cleanOptions, type OptionsPicker, type OptionsPreview } from "./options";
import { MOCK_VOICES, PICKER_LANGS, VOICE_ID, type Choices, type Gender, type Picker, type PickerLang } from "./types";

/**
 * Where the voice picker gets the catalogue and saves the choice. `mock` = the approved catalogue of 28 Oct and ONE small cookie for the choice, no real voices (the sounds are tones); `on` = C1's API (lib/api/voice-picker.ts, C1's contract);
 * `off` = the part is not there. Every move checks its input again here (the browser is not trusted): a language of the four, a voice id of the catalogue. SERVER ONLY.
 */
export type Ctx = { token: string; tenantId: string };
export const MOCK_COOKIE = "sme_voicepick_mock";
export type SaveError = "invalid" | "forbidden" | "read_only" | "not_available" | "down";
export type Saved<T> = { ok: true; data: T } | { ok: false; error: SaveError };

type Jar = { gender: Gender; choices: Choices };
const parseJar = (v: unknown): Jar | null => {
  if (typeof v !== "object" || v === null || Array.isArray(v)) return null;
  const r = v as Record<string, unknown>;
  const gender: Gender = r.gender === "male" ? "male" : "female";
  const raw = typeof r.choices === "object" && r.choices !== null && !Array.isArray(r.choices) ? (r.choices as Record<string, unknown>) : {};
  const choices: Choices = {};
  for (const l of PICKER_LANGS) {
    const c = raw[l];
    if (typeof c === "string" && MOCK_VOICES.some((x) => x.id === c && x.language === l && x.gender === gender)) choices[l] = c;
  }
  return { gender, choices };
};
const NONE: Jar = { gender: "female", choices: {} };
const mock = async (): Promise<Picker> => {
  const jar = await readJar(MOCK_COOKIE, parseJar, NONE);
  const active: Choices = {};
  for (const l of PICKER_LANGS) {
    const mine = MOCK_VOICES.filter((v) => v.language === l && v.gender === jar.gender);
    const id = mine.find((v) => v.id === jar.choices[l])?.id ?? mine.find((v) => v.isDefault)?.id;
    if (id) active[l] = id;
  }
  return { gender: jar.gender, voices: [...MOCK_VOICES], choices: jar.choices, active, fake: true };
};

const refusal = (error: unknown): SaveError => {
  if (error instanceof ApiRequestError) {
    if (error.code === "workspace_read_only") return "read_only";
    if (error.status === 403) return "forbidden";
    if (error.status === 422 || error.status === 400) return "invalid";
  }
  return "down";
};

export async function readVoicePicker(ctx: Ctx): Promise<{ mode: "off" } | { mode: "unavailable" } | { mode: "ok"; data: OptionsPicker }> {
  const mode = voicePickerScreens();
  if (mode === "off") return { mode: "off" };
  if (mode === "mock") return { mode: "ok", data: await mock() };
  try {
    const data = await getVoicePicker(ctx.token, ctx.tenantId);
    if (voiceStyleScreens() !== "on") delete data.voiceStyles; // the web's own switch: off = the "Adjust" panel as before, whatever the API sends
    return { mode: "ok", data };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return { mode: "unavailable" };
  }
}

/** `voiceId` null = back to the default. */
export async function saveVoiceChoice(ctx: Ctx, language: unknown, voiceId: unknown): Promise<Saved<Picker>> {
  const mode = voicePickerScreens();
  if (mode === "off") return { ok: false, error: "not_available" };
  if (typeof language !== "string" || !(PICKER_LANGS as readonly string[]).includes(language)) return { ok: false, error: "invalid" };
  if (voiceId !== null && (typeof voiceId !== "string" || !VOICE_ID.test(voiceId))) return { ok: false, error: "invalid" };
  const lang = language as PickerLang;
  if (mode === "mock") {
    const jar = await readJar(MOCK_COOKIE, parseJar, NONE);
    // C1 (decided 20 Nov): a voice of EITHER gender is accepted, and it switches the assistant's gender in the same call (the other languages go back to the new gender's defaults)
    const picked = voiceId === null ? null : MOCK_VOICES.find((x) => x.id === voiceId && x.language === lang);
    if (voiceId !== null && !picked) return { ok: false, error: "invalid" };
    const gender = picked ? picked.gender : jar.gender;
    const next: Choices = gender === jar.gender ? { ...jar.choices } : {};
    if (voiceId === null) delete next[lang];
    else next[lang] = voiceId;
    if (!(await writeJar(MOCK_COOKIE, { gender, choices: next }))) return { ok: false, error: "invalid" };
    return { ok: true, data: await mock() };
  }
  try {
    return { ok: true, data: await putVoiceChoice(ctx.token, ctx.tenantId, lang, voiceId) };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return { ok: false, error: refusal(error) };
  }
}

/** Female or Male for the whole workspace. The choices of the other gender are dropped (the defaults of the new gender speak until the person picks). */
export async function saveVoiceGender(ctx: Ctx, gender: unknown): Promise<Saved<Picker>> {
  const mode = voicePickerScreens();
  if (mode === "off") return { ok: false, error: "not_available" };
  if (gender !== "female" && gender !== "male") return { ok: false, error: "invalid" };
  if (mode === "mock") {
    if (!(await writeJar(MOCK_COOKIE, { gender, choices: {} }))) return { ok: false, error: "invalid" };
    return { ok: true, data: await mock() };
  }
  try {
    return { ok: true, data: await putVoiceGender(ctx.token, ctx.tenantId, gender) };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return { ok: false, error: refusal(error) };
  }
}

/**
 * The live "Hear it" of the voice card: the workspace's SAVED opening line spoken by `voiceId` (a listed voice of the language; C1 #996: `POST /voices/preview {language, voice_id, tone}`), in the tone on the screen. With no `voiceId` it is the voice in force. Spends characters, so only on a press.
 * The test mode has no sound ({audio: null, fake: true}). 404 `no_preview` = no voice service here (audio null); 429 passes on as "rate"; 422 (`unknown_voice`, or an older API that does not take the field) as "unknown_voice". The answer carries `voiceId`, the voice that really spoke.
 */
export async function hearActive(ctx: Ctx, language: unknown, voiceId: unknown = null, tone: unknown = null): Promise<Saved<Preview> | { ok: false; error: "rate" | "unknown_voice" }> {
  const mode = voicePickerScreens();
  if (mode === "off") return { ok: false, error: "not_available" };
  if (typeof language !== "string" || !(PICKER_LANGS as readonly string[]).includes(language)) return { ok: false, error: "invalid" };
  if (voiceId !== null && voiceId !== undefined && (typeof voiceId !== "string" || !VOICE_ID.test(voiceId))) return { ok: false, error: "invalid" };
  if (tone !== null && tone !== undefined && tone !== "friendly" && tone !== "respectful" && tone !== "quick") return { ok: false, error: "invalid" };
  if (mode === "mock") return { ok: true, data: { audio: null, fake: true } };
  try {
    return { ok: true, data: await previewSpoken(ctx.token, ctx.tenantId, { language: language as CallLang, text: null, mentionAi: null, voiceId: (voiceId as string | null | undefined) ?? null, tone: (tone as "friendly" | "respectful" | "quick" | null | undefined) ?? null }) };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    if (error instanceof PreviewUnsupported) return { ok: false, error: "not_available" };
    if (error instanceof ApiRequestError && error.status === 429) return { ok: false, error: "rate" };
    if (error instanceof ApiRequestError && error.status === 422) return { ok: false, error: "unknown_voice" };
    return { ok: false, error: refusal(error) };
  }
}

/** The example words under the tones (`voice-preview/text`): the text, or null where the API has none (the test mode, an older API, any failure: the screen then shows its own sentence). */
export async function toneExample(ctx: Ctx, language: unknown, tone: unknown): Promise<string | null> {
  if (voicePickerScreens() !== "on") return null;
  if (typeof language !== "string" || !(PICKER_LANGS as readonly string[]).includes(language)) return null;
  if (tone !== "friendly" && tone !== "respectful" && tone !== "quick") return null;
  try {
    return await getToneExample(ctx.token, ctx.tenantId, language, tone);
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
}

/** What a voice-options move can answer, in closed words (C1's voice-options-preview.md, section 7). */
export type OptionsError = SaveError | "rate" | "unavailable" | "unknown_voice" | "not_supported" | "out_of_range" | "not_heard";
const optionsRefusal = (error: unknown): OptionsError => {
  if (error instanceof ApiRequestError) {
    if (error.code === "workspace_read_only") return "read_only";
    if (error.code === "no_preview" || error.status === 404 || error.status === 405) return "not_available";
    if (error.code === "rate_limited" || error.status === 429) return "rate";
    if (error.code === "preview_unavailable" || error.status === 503) return "unavailable";
    if (error.code === "address_not_saveable") return "invalid"; // an API from before 2 Dec evening: it still refused sir and madam in a save
    if (error.code === "options_not_heard") return "not_heard";
    if (error.code === "unknown_voice") return "unknown_voice";
    if (error.code === "option_not_supported") return "not_supported";
    if (error.code === "option_out_of_range") return "out_of_range";
    if (error.status === 403) return "forbidden";
    if (error.status === 422 || error.status === 400) return "invalid";
  }
  return "down";
};

/**
 * "Hear it" with ALL the options (C1: `POST /voices/options-preview`): ONE short sample of the real call, rendered with every value in `options` together. Each press is one paid render, so only on a press (never on a change).
 * The test mode has no sound. The browser's values are cleaned here (known keys, small numbers, the two word lists); the API refuses what a voice does not have.
 */
export async function hearWithOptions(ctx: Ctx, language: unknown, voiceId: unknown, options: unknown): Promise<{ ok: true; data: OptionsPreview } | { ok: false; error: OptionsError }> {
  const mode = voicePickerScreens();
  if (mode === "off" || mode === "mock") return { ok: false, error: "not_available" };
  if (typeof language !== "string" || !(PICKER_LANGS as readonly string[]).includes(language)) return { ok: false, error: "invalid" };
  if (typeof voiceId !== "string" || !VOICE_ID.test(voiceId)) return { ok: false, error: "invalid" };
  const clean = cleanOptions(options);
  if (!clean) return { ok: false, error: "invalid" };
  try {
    return { ok: true, data: await postOptionsPreview(ctx.token, ctx.tenantId, { language, voice_id: voiceId, ...clean }) };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return { ok: false, error: optionsRefusal(error) };
  }
}

/**
 * "Use this voice" with the options that were HEARD (C1: the same `PUT /voices` with `options` and `heard` = the preview id). The API checks that this workspace heard exactly these options in the last 24 hours (409 `options_not_heard`),
 * Every option is savable, sir and madam too (owner, 2 Dec 2026): the screen warns that every caller will be called that.
 */
export async function saveVoiceWithOptions(ctx: Ctx, language: unknown, voiceId: unknown, options: unknown, heard: unknown): Promise<{ ok: true; data: Picker } | { ok: false; error: OptionsError }> {
  const mode = voicePickerScreens();
  if (mode === "off" || mode === "mock") return { ok: false, error: "not_available" };
  if (typeof language !== "string" || !(PICKER_LANGS as readonly string[]).includes(language)) return { ok: false, error: "invalid" };
  if (typeof voiceId !== "string" || !VOICE_ID.test(voiceId)) return { ok: false, error: "invalid" };
  if (typeof heard !== "string" || !/^[0-9a-f]{8,64}$/.test(heard)) return { ok: false, error: "not_heard" };
  const clean = cleanOptions(options);
  if (!clean) return { ok: false, error: "invalid" };
  try {
    return { ok: true, data: await putVoiceWithOptions(ctx.token, ctx.tenantId, language as PickerLang, voiceId, clean, heard) };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return { ok: false, error: optionsRefusal(error) };
  }
}
