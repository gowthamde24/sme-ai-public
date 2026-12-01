import fs from "node:fs";
import path from "node:path";

import { parseGallery } from "./voice-gallery-types";

/**
 * Whether the home page offers the voice gallery. SERVER ONLY, read at each request. No unless `VOICE_GALLERY=1` (off by default: nothing of a speech provider is published without that provider's written permission and the owner's
 * release yes), and then only when the manifest names at least one voice whose sound file is there. The files are NOT in the repository (public/samples/.gitignore): adding them is publishing them, whatever this switch says.
 */
export function voiceGalleryOn(flag: string | undefined = process.env.VOICE_GALLERY, dir: string = path.join(process.cwd(), "public", "samples", "voices")): boolean {
  if (flag !== "1") return false;
  try {
    const voices = parseGallery(JSON.parse(fs.readFileSync(path.join(dir, "manifest.json"), "utf8")));
    return voices.some((v) => fs.existsSync(path.join(dir, `${v.id}.mp3`)));
  } catch {
    return false;
  }
}
