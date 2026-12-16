import { ADDRESSES, STYLES, parseControls, parseNoControls, parseSavedOptions, type Address, type NamedChoice, type OptionPreset, type OptionsPicker, type OptionStyle, type Options } from "./options";
import { parsePicker, VOICE_ID } from "./types";

/**
 * The voice list WITH the options part of C1's voice-options-preview.md (2 Dec 2026): each voice item's `controls`, `no_controls` and `saved_options`, and the top-level `option_presets`. SERVER ONLY: it lives apart from
 * types.ts on purpose, because types.ts is in the browser bundle of several pages and these pages have a size budget; only lib/api/voice-picker.ts and lib/api/voice-options.ts read the list through here.
 * An older answer (no controls) reads as before: no voice has controls, so no "Adjust" button is drawn.
 */
const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

function optionsOfPreset(o: unknown): Options | null {
  if (!isRecord(o)) return null;
  const options: Options = {};
  for (const k of ["speed", "volume", "pitch", "variation"] as const) if (typeof o[k] === "number" && Number.isFinite(o[k])) options[k] = o[k] as number;
  if ((ADDRESSES as readonly unknown[]).includes(o.address)) options.address = o.address as Address;
  if ((STYLES as readonly unknown[]).includes(o.style)) options.style = o.style as OptionStyle;
  return options;
}

/** `option_presets` (C1: `[{id, label, approved, options: {cartesia: {...}, sarvam: {...}}}]`; an older shape had `name` and one flat `options`). Only a preset the data says is approved (`approved` is not false) is kept. */
function presetsOf(v: unknown): OptionPreset[] {
  if (!Array.isArray(v)) return [];
  return v
    .flatMap((x): OptionPreset[] => {
      if (!isRecord(x) || typeof x.id !== "string" || !/^[a-z0-9_]{1,30}$/.test(x.id) || x.approved === false) return [];
      const name = typeof x.label === "string" ? x.label : typeof x.name === "string" ? x.name : "";
      if (name.trim() === "" || name.length > 30 || !isRecord(x.options)) return [];
      const byProvider: NonNullable<OptionPreset["byProvider"]> = {};
      for (const p of ["cartesia", "sarvam"] as const) {
        const o = optionsOfPreset(x.options[p]);
        if (o) byProvider[p] = o;
      }
      if (Object.keys(byProvider).length > 0) return [{ id: x.id, name: name.trim(), byProvider }];
      const flat = optionsOfPreset(x.options);
      return flat ? [{ id: x.id, name: name.trim(), options: flat }] : [];
    })
    .slice(0, 6);
}

const WORD = /^[a-z_]{2,20}$/;
const words = (v: unknown, max: number): Partial<Record<string, string>> => {
  const out: Partial<Record<string, string>> = {};
  if (isRecord(v)) for (const [lang, text] of Object.entries(v).slice(0, 12)) if (/^[a-z]{2}$/.test(lang) && typeof text === "string" && text.trim() !== "" && text.length <= max) out[lang] = text.trim();
  return out;
};
const choicesOf = (v: unknown): NamedChoice[] =>
  Array.isArray(v) ? v.flatMap((x): NamedChoice[] => (isRecord(x) && typeof x.id === "string" && WORD.test(x.id) && words(x.label, 40).en ? [{ id: x.id, label: words(x.label, 40), blurb: words(x.blurb, 120), isDefault: x.default === true }] : [])).slice(0, 8) : [];

export function parseWithOptions(json: unknown): OptionsPicker | null {
  const picker = parsePicker(json);
  if (!picker || !isRecord(json) || !Array.isArray(json.languages)) return picker;
  const raw = new Map<string, Record<string, unknown>>();
  for (const row of json.languages) {
    if (!isRecord(row) || !Array.isArray(row.voices)) continue;
    for (const r of row.voices) if (isRecord(r) && typeof r.id === "string" && VOICE_ID.test(r.id)) raw.set(`${String(row.language)}/${r.id}`, r);
  }
  const voices = picker.voices.map((v) => {
    const r = raw.get(`${v.language}/${v.id}`);
    const controls = r ? parseControls(r.controls) : null;
    const saved = r && isRecord(r.saved_options) ? r.saved_options : null;
    const chosen = {
      ...(r?.sample_voice === true ? { sampleVoice: true } : {}),
      ...(typeof saved?.voice_style === "string" && WORD.test(saved.voice_style) ? { savedStyle: saved.voice_style } : {}),
      ...(typeof saved?.loudness === "string" && WORD.test(saved.loudness) ? { savedLoudness: saved.loudness } : {}),
    };
    return controls && r ? { ...v, ...chosen, controls, noControls: parseNoControls(r.no_controls), savedOptions: parseSavedOptions(r.saved_options, controls) } : { ...v, ...chosen };
  });
  const styles = choicesOf(json.voice_styles);
  const loudness = choicesOf(json.loudness);
  return { ...picker, voices, optionPresets: presetsOf(json.option_presets), ...(styles.length > 1 ? { voiceStyles: { styles, loudness } } : {}) };
}
