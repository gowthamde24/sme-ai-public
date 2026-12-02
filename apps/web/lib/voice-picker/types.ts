import type { CallLang } from "@/lib/assistant/types";

import type { Controls, NumberControl, Options } from "./options";

/**
 * The voice picker (owner decision 28 Oct, job-voice-picker.md; Settings > AI assistant > Voice): the catalogue of approved voices, and the voice the workspace chose for each language (none = the default of that language). The shapes the screen reads;
 * every answer is checked (lib/api/voice-picker.ts has C1's contract). A sample is a short recording made ONCE for each voice and kept as a file: the browser plays it through this app's own route.
 */
export const PICKER_LANGS = ["te", "en", "hi", "kn", "ta", "ml"] as const satisfies readonly CallLang[];
/** Every supported language, the workspace's own first (in the catalogue's order inside each group): the Voice section draws a row for all of them. */
export function pickerOrder(own: readonly string[]): PickerLang[] {
  return [...PICKER_LANGS.filter((l) => own.includes(l)), ...PICKER_LANGS.filter((l) => !own.includes(l))];
}
export type PickerLang = (typeof PICKER_LANGS)[number];
/** The languages the phone voice is offered in now, in this order (owner, 9 Nov 2026): Telugu, Kannada, English, Hindi. Tamil, Malayalam and Marathi stay hidden while they are paused. */
export const LIVE_LANGS = ["te", "kn", "en", "hi"] as const satisfies readonly PickerLang[];
export const GENDERS = ["female", "male"] as const;
export type Gender = (typeof GENDERS)[number];
export const VOICE_ID = /^[a-z0-9][a-z0-9_.-]{1,59}$/;

export const SOUNDS_LIKE = ["warm_friendly", "calm_reassuring", "bright_young", "energetic", "deep_confident"] as const;
export type SoundsLike = (typeof SOUNDS_LIKE)[number];
export type PickerVoice = {
  id: string;
  language: PickerLang;
  /** The voice's first name ("Janvi"). */
  name: string;
  /** A short label in plain words ("Calm", "Cheerful", "Male"), as the catalogue says it (the first of the tags). */
  label: string;
  /** The style tags in plain words (calm, warm, deep, bright, young, mature, energetic), lower case. */
  tags: string[];
  /** The catalogue's two or three suggestions for the language: they carry a "Recommended" badge. */
  recommended: boolean;
  /** C1's voice category (voices-tones.md 'Voice categories'): exactly one of the five, or null when the API does not say (an older answer). */
  soundsLike: SoundsLike | null;
  gender: Gender;
  isDefault: boolean;
  /** A path on the API of the pre-rendered sample, or null when there is none yet. The browser never gets it: it asks this app's route. */
  sampleUrl: string | null;
  /** The pre-rendered file exists (C1: `sample_ready`). false = the file answers 404 and ONLY the live "Hear it" can play this voice (it speaks the voice in force). An answer without the field is read as "ready when it names a file". */
  sampleReady: boolean;
  /** The exact words of the sample (C1's `sample_text`), shown under the voice once it has been played; null when the API does not say. */
  sampleText: string | null;
  /** C1's tuned-voices.md (1 Dec 2026): a preset made from `baseVoiceId` with the delivery Stack19 tested by ear for phone calls. NOT a voice of our own (never say or imply it). Absent = an API from before it. */
  tuned?: boolean;
  baseVoiceId?: string | null;
  /** The server's words for the badge ("Tuned by Stack19 for phone calls"), shown when it sends them. */
  tunedNote?: string | null;
  /** Who makes the voice ("cartesia" or "sarvam"), for the line "Voice by {provider}" in the details of a tuned voice. */
  provider?: "cartesia" | "sarvam" | null;
  /** C1's voice-options-preview.md (2 Dec 2026): the controls THIS voice has (a control is drawn only if it is a key), the four numbers it does not have, and what the workspace saved for it. Absent = the switch is off or an older API: no "Adjust" button. */
  controls?: Controls | null;
  noControls?: NumberControl[];
  savedOptions?: Options | null;
};
/** A quick preset (Calm, Warm, Quick): it only FILLS the controls. The list is empty until the owner has approved each by ear; the names are data. */
export type OptionPreset = { id: string; name: string; options: Options };
export type Choices = Partial<Record<PickerLang, string | null>>;
/** `gender`: the ONE switch of the workspace (Female / Male); `voices` has the voices of both genders for every language (the screen shows the ones of the gender), `choices` the voice picked per language. */
export type Picker = { gender: Gender; voices: PickerVoice[]; choices: Choices; /** The voice that SPEAKS now for each language (C1: `active_id`): the choice, else the default. Absent in an older answer: the screen works it out. */ active: Choices; fake: boolean; /** C1's `option_presets` (empty until the owner approves each by ear). */ optionPresets?: OptionPreset[] };

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const isPickerLang = (l: unknown): l is PickerLang => (PICKER_LANGS as readonly unknown[]).includes(l);

/** The path of a sample: on the API (a plain path that starts with a slash, no host, no way up and out), or nothing. */
export const safeSamplePath = (v: unknown): string | null => (typeof v === "string" && /^\/[A-Za-z0-9_\-./]{1,200}(\?[A-Za-z0-9_\-.=&]{1,100})?$/.test(v) && !v.includes("..") && !v.startsWith("//") ? v : null);

export function parsePicker(json: unknown): Picker | null {
  if (!isRecord(json) || !Array.isArray(json.languages)) return null;
  const voices: PickerVoice[] = [];
  const choices: Choices = {};
  const active: Choices = {};
  for (const row of json.languages) {
    if (!isRecord(row) || typeof row.language !== "string" || !Array.isArray(row.voices)) return null;
    if (!isPickerLang(row.language)) continue; // a language the picker has no row for is left out
    const language = row.language;
    for (const r of row.voices) {
      if (!isRecord(r) || typeof r.id !== "string" || !VOICE_ID.test(r.id) || typeof r.name !== "string" || r.name.length < 1 || r.name.length > 40 || (r.label !== undefined && (typeof r.label !== "string" || r.label.length > 30)) || typeof r.default !== "boolean") return null;
      if (!(GENDERS as readonly unknown[]).includes(r.gender)) return null;
      const tags = Array.isArray(r.tags) ? r.tags.filter((x): x is string => typeof x === "string" && x.length > 0 && x.length <= 20).slice(0, 6).map((x) => x.toLowerCase()) : [];
      voices.push({ id: r.id, language, name: r.name, label: typeof r.label === "string" && r.label !== "" ? r.label : (tags[0] ?? ""), tags: tags.length > 0 ? tags : typeof r.label === "string" && r.label !== "" ? [r.label.toLowerCase()] : [], recommended: r.recommended === true, soundsLike: (SOUNDS_LIKE as readonly unknown[]).includes(r.sounds_like) ? (r.sounds_like as SoundsLike) : null, gender: r.gender as Gender, isDefault: r.default, sampleUrl: r.sample_url === null || r.sample_url === undefined ? null : safeSamplePath(r.sample_url), sampleReady: r.sample_ready === undefined ? typeof r.sample_url === "string" : r.sample_ready === true && typeof r.sample_url === "string", sampleText: typeof r.sample_text === "string" && r.sample_text.trim() !== "" && r.sample_text.length <= 1000 ? r.sample_text : null, ...(r.tuned === true ? { tuned: true, baseVoiceId: typeof r.base_voice_id === "string" && VOICE_ID.test(r.base_voice_id) ? r.base_voice_id : null, tunedNote: typeof r.tuned_note === "string" && r.tuned_note.trim() !== "" && r.tuned_note.length <= 300 ? r.tuned_note.trim() : null } : {}), ...(r.provider === "cartesia" || r.provider === "sarvam" ? { provider: r.provider } : {}) });
    }
    if (typeof row.active_id === "string" && VOICE_ID.test(row.active_id)) active[language] = row.active_id;
    const chosen = row.chosen_id;
    if (chosen === undefined || chosen === null) continue;
    if (typeof chosen !== "string" || !VOICE_ID.test(chosen)) return null;
    choices[language] = chosen;
  }
  return { gender: json.gender === "male" ? "male" : "female", voices, choices, active, fake: json.fake === true };
}

/** The voice in force for a language: the one chosen, if it is still in the catalogue (and of the workspace's gender), else the default of that gender. */
export function inForce(picker: Picker, language: PickerLang): PickerVoice | null {
  const mine = picker.voices.filter((v) => v.language === language && v.gender === picker.gender);
  return mine.find((v) => v.id === picker.choices[language]) ?? mine.find((v) => v.isDefault) ?? null;
}

/** The catalogue as the test screens (VOICE_PICKER_SCREENS=mock) show it. */
const V = (id: string, language: PickerLang, name: string, gender: Gender, tags: string[], o: { isDefault?: boolean; recommended?: boolean; ready?: boolean } = {}): PickerVoice => ({ id, language, name, label: tags[0] ?? "", tags, soundsLike: null, gender, isDefault: o.isDefault === true, recommended: o.recommended === true, sampleUrl: `/mock/${id}`, sampleReady: o.ready !== false, sampleText: null });
/** The short list as C1's voices-tones contract describes it (21 Nov 2026): per language and gender, two voices of different providers (one pre-rendered, one that is only heard live), the default first and the only one marked Recommended. */
export const MOCK_VOICES: readonly PickerVoice[] = [
  V("te-ramya", "te", "Ramya", "female", ["warm"], { isDefault: true, recommended: true }),
  V("te-kavitha", "te", "Kavitha", "female", ["calm"], { ready: false }),
  V("te-karthik", "te", "Karthik", "male", ["calm"], { isDefault: true, recommended: true }),
  V("te-naveen", "te", "Naveen", "male", ["bright"], { ready: false }),
  V("en-janvi", "en", "Janvi", "female", ["warm"], { isDefault: true, recommended: true }),
  V("en-sophia", "en", "Sophia", "female", ["bright"], { ready: false }),
  V("en-dev", "en", "Dev", "male", ["calm"], { isDefault: true, recommended: true }),
  V("en-aarav", "en", "Aarav", "male", ["bright"], { ready: false }),
  V("hi-sanya", "hi", "Sanya", "female", ["calm"], { isDefault: true, recommended: true }),
  V("hi-pooja", "hi", "Pooja", "female", ["warm"], { ready: false }),
  V("hi-kabir", "hi", "Kabir", "male", ["calm"], { isDefault: true, recommended: true }),
  V("hi-rohan", "hi", "Rohan", "male", ["bright"], { ready: false }),
  V("kn-disha", "kn", "Disha", "female", ["warm"], { isDefault: true, recommended: true }),
  V("kn-chaitra", "kn", "Chaitra", "female", ["calm"], { ready: false }),
  V("kn-prakash", "kn", "Prakash", "male", ["calm"], { isDefault: true, recommended: true }),
  V("kn-chetan", "kn", "Chetan", "male", ["bright"], { ready: false }),
  V("ta-meena", "ta", "Meena", "female", ["warm"], { isDefault: true, recommended: true }),
  V("ta-vijay", "ta", "Vijay", "male", ["calm"], { isDefault: true, recommended: true }),
  V("ml-anjali", "ml", "Anjali", "female", ["calm"], { isDefault: true, recommended: true }),
  V("ml-arun", "ml", "Arun", "male", ["calm"], { isDefault: true, recommended: true }),
];
