/**
 * The language of the whole document for a public-site address ("/te/pricing" -> "te"). A screen reader and a search engine read `<html lang>`: it was "en" on every
 * page, Telugu, Hindi and Kannada ones too (site audit, 5 Dec 2026). The app's own pages (/app, /login) keep "en": they mark their language on the parts themselves.
 * `path` comes from the proxy's `x-sme-path` (never from the request line of a caller: the proxy overwrites it).
 */
const PREFIX = /^\/(te|hi|kn|ta)(?=\/|\?|$)/;
export function htmlLangFor(path: string | null | undefined): "en" | "te" | "hi" | "kn" | "ta" {
  const m = PREFIX.exec(path ?? "");
  return (m?.[1] as "te" | "hi" | "kn" | "ta" | undefined) ?? "en";
}
