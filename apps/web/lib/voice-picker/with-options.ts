import { parseControls, parseNoControls, parseSavedOptions, type OptionPreset, type OptionsPicker, type Options } from "./options";
import { parsePicker, VOICE_ID } from "./types";

/**
 * The voice list WITH the options part of C1's voice-options-preview.md (2 Dec 2026): each voice item's `controls`, `no_controls` and `saved_options`, and the top-level `option_presets`. SERVER ONLY: it lives apart from
 * types.ts on purpose, because types.ts is in the browser bundle of several pages and these pages have a size budget; only lib/api/voice-picker.ts and lib/api/voice-options.ts read the list through here.
 * An older answer (no controls) reads as before: no voice has controls, so no "Adjust" button is drawn.
 */
const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

function presetsOf(v: unknown): OptionPreset[] {
  if (!Array.isArray(v)) return [];
  return v
    .flatMap((x) => {
      if (!isRecord(x) || typeof x.id !== "string" || !/^[a-z0-9_]{1,30}$/.test(x.id) || typeof x.name !== "string" || x.name.trim() === "" || x.name.length > 30 || !isRecord(x.options)) return [];
      const options: Options = {};
      for (const k of ["speed", "volume", "pitch", "variation"] as const) if (typeof x.options[k] === "number" && Number.isFinite(x.options[k])) options[k] = x.options[k] as number;
      return [{ id: x.id, name: x.name.trim(), options }];
    })
    .slice(0, 6);
}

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
    return controls && r ? { ...v, controls, noControls: parseNoControls(r.no_controls), savedOptions: parseSavedOptions(r.saved_options, controls) } : v;
  });
  return { ...picker, voices, optionPresets: presetsOf(json.option_presets) };
}
