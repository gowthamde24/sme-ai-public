import type { Lang } from "@/i18n/lang";
import type { Refusal, SetupDraft } from "@/lib/api/setup-draft";

import { preparePhoto } from "../../catalogue/prepare-photo";
import { postFile } from "../../cc/post";
import { endingOf, fileAllowed, MAX_SETUP_FILE_BYTES, type DraftOutcome } from "./logic";

/**
 * A picked file for a draft: a photo is made smaller first by the catalogue's own rule, then the bytes go to this app's OWN route `<workspace>/setup-draft` (cc/post.ts: no token, never the API). The file's name stays here: only its ending is
 * in the address, because addresses are written to server logs.
 */
export async function sendFile(base: string, file: File, language: Lang): Promise<DraftOutcome> {
  let ending = endingOf(file.name);
  if (!fileAllowed(ending)) return { ok: false, code: "file_type" };
  if (file.size === 0) return { ok: false, code: "file_unreadable" };
  let blob: Blob = file;
  if (["jpg", "jpeg", "png", "webp"].includes(ending)) {
    const ready = await preparePhoto(file); // (refused = over the catalogue's 5 MB, or a type the browser did not name: our own limit decides below)
    if (ready.ok && ready.blob !== file) [blob, ending] = [ready.blob, "jpg"];
  }
  if (blob.size > MAX_SETUP_FILE_BYTES) return { ok: false, code: "file_too_large" };
  const out = await postFile<SetupDraft>(`${base}/setup-draft?${new URLSearchParams({ ending, language }).toString()}`, blob, "application/octet-stream");
  if (out.ok) return { ok: true, draft: out.data };
  if (out.code) return { ok: false, code: out.code as Refusal }; // (our own route: always one of the closed words)
  return { ok: false, code: out.kind === "forbidden" || out.kind === "rate_limited" ? out.kind : "failed" };
}
