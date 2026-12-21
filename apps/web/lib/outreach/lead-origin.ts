import { RULE_SOURCES, isSourceTag } from "./types";

type T = (key: string, vars?: Record<string, string | number>) => string;

/** A lead source's plain name ("Meta lead ads"), or the tag as it came for one this web does not know. */
export const sourceName = (t: T, source: string | null): string | null => (source === null ? null : isSourceTag(source) ? t(`ld.source.${source}`) : source);

/**
 * How a lead was added, in words. The database says `created_via = "import"` for EVERY lead that came in through a lead source (a form, an ad, a portal, a forwarded e-mail), not only for a file (C1, 22 Dec 2026): such a lead says where
 * it came from ("From Meta lead ads"); "Imported from a file" stays for a real file or sheet. A Meta reviewer opens exactly this page.
 */
export function leadOrigin(t: T, createdVia: string, source: string | null): string {
  if (createdVia === "import" && source !== null && source !== "google_sheet" && (RULE_SOURCES as readonly string[]).includes(source)) return t("lead.origin.source", { source: sourceName(t, source) ?? source });
  return createdVia in { manual: 1, import: 1, agent: 1 } ? t(`lead.origin.${createdVia}`) : createdVia;
}
