/**
 * The language of the whole document for an address ("/te/pricing" -> "te"). A screen reader and a search engine read `<html lang>`: it was "en" on every
 * page, Telugu, Hindi and Kannada ones too (site audit, 5 Dec 2026). The pages whose words follow the visitor's COOKIE (the home page at "/" and "/landing",
 * the legal pages) take the cookie's language, and so do the sign-in, sign-up, set-up and account pages (translated since 9 Dec 2026; the app speaks no Tamil, so a Tamil cookie reads "en" there).
 * Every other address without a prefix is an English page. The app's own pages (/app) keep "en": they mark their language on the parts themselves. `path` comes from the proxy's `x-sme-path` (never from the request line of a caller: the proxy overwrites it).
 */
const PREFIX = /^\/(te|hi|kn|ta)(?=\/|\?|$)/;
const BY_COOKIE = /^\/(landing|privacy|terms|data-deletion|refund-policy|acceptable-use\/policy)?(?=\?|$)/;
/** An address outside the public site: the app, signing in and signing up. */
const APP = /^\/(app|login|signup|setup|auth|staff|connect|invite)(?=\/|\?|$)/;
/** The sign-in, sign-up, set-up and account pages: their words follow the person's language cookie. */
const AUTH_BY_COOKIE = /^\/(login|signup|setup|auth)(?=\/|\?|$)/;
type DocLang = "en" | "te" | "hi" | "kn" | "ta";

export function htmlLangFor(path: string | null | undefined, cookie: DocLang = "en"): DocLang {
  const p = path ?? "";
  const m = PREFIX.exec(p);
  if (m) return m[1] as DocLang;
  if (AUTH_BY_COOKIE.test(p)) return cookie === "ta" ? "en" : cookie;
  return BY_COOKIE.test(p) ? cookie : "en";
}

/** The language of the words the outer frame draws (the cookie notice): the page's own on the public site, the visitor's choice in the app and when there is no address. */
export function frameLangFor(path: string | null | undefined, cookie: DocLang): DocLang {
  return !path || APP.test(path) ? cookie : htmlLangFor(path, cookie);
}
