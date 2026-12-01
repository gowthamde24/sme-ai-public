/**
 * The website's "hear all the voices" gallery: what a checked `public/samples/voices/manifest.json` is (written by scripts/voice-gallery.mjs from the product's voice catalogue). No server code here: the browser reads the same file
 * when the person opens the gallery. A voice's sound file is always `<id>.mp3` beside the manifest, so the manifest cannot point anywhere else.
 */
import removed from "./voice-gallery-removed.json";

export const GALLERY_LANGS = ["te", "hi", "kn", "en", "ta", "ml", "mr"] as const;
export type GalleryLang = (typeof GALLERY_LANGS)[number];
export const GALLERY_LANG_NAMES: Record<GalleryLang, string> = { te: "తెలుగు", hi: "हिन्दी", kn: "ಕನ್ನಡ", en: "English", ta: "தமிழ்", ml: "മലയാളം", mr: "मराठी" };
export type GalleryVoice = { id: string; language: GalleryLang; name: string; gender: "female" | "male"; src: string };

export const GALLERY_PATH = "/samples/voices";

export function parseGallery(json: unknown): GalleryVoice[] {
  const rec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
  if (!rec(json) || json.version !== 1 || !Array.isArray(json.voices)) return [];
  const out: GalleryVoice[] = [];
  for (const v of json.voices.slice(0, 400)) {
    if (!rec(v)) continue;
    const id = typeof v.id === "string" && /^[a-z0-9_-]{1,80}$/.test(v.id) ? v.id : null;
    const language = (GALLERY_LANGS as readonly unknown[]).includes(v.language) ? (v.language as GalleryLang) : null;
    const name = typeof v.name === "string" && v.name.trim() !== "" && v.name.length <= 40 ? v.name.trim() : null;
    const gender = v.gender === "female" || v.gender === "male" ? v.gender : null;
    if (id && !removed.ids.includes(id) && language && name && gender && !out.some((x) => x.id === id)) out.push({ id, language, name, gender, src: `${GALLERY_PATH}/${id}.mp3` });
  }
  return out;
}
