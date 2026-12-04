import type { ReadKind } from "./types";

/** Which source the import page opens on, from `?source=` (the cards of Lead sources and the Leads page link with it): sheet, file, paste or vcf (a contacts file). Anything else: the file. */
export function startOf(v: unknown): ReadKind {
  const one = Array.isArray(v) ? v[0] : v;
  return one === "sheet" ? "sheet" : one === "paste" ? "paste" : one === "vcf" ? "vcard" : "file";
}
