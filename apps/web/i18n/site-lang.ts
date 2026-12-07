import { LANGUAGE_NAMES, type SiteLang } from "@/i18n/lang";

/**
 * The languages of the PUBLIC SITE as runtime values (the type `SiteLang` lives in i18n/lang.ts). A file of its own on purpose: the app's script must not carry them (the route-JS ceilings): only the website's modules import this file.
 */
export const SITE_LANGS: readonly SiteLang[] = ["en", "te", "hi", "kn", "ta"];
export const SITE_LANGUAGE_NAMES: Record<SiteLang, { english: string; native: string }> = { ...LANGUAGE_NAMES, ta: { english: "Tamil", native: "தமிழ்" } };
/**
 * The languages the visitor is OFFERED (switcher, footer): Tamil is hidden until its pages are fully translated and its samples exist (owner, 5 Dec 2026: "Tamil later"). Its pages still answer, as a
 * "noindex" page that shows its own language in the switcher, so nobody who has a link is left with nothing.
 */
export const SITE_LANGS_SHOWN: readonly SiteLang[] = ["en", "te", "hi", "kn"];
export const shownLangs = (current: SiteLang): readonly SiteLang[] => (SITE_LANGS_SHOWN.includes(current) ? SITE_LANGS_SHOWN : [...SITE_LANGS_SHOWN, current]);
export const isSiteLang = (v: unknown): v is SiteLang => typeof v === "string" && (SITE_LANGS as readonly string[]).includes(v);

/** The language cookie as the PUBLIC SITE reads it (the home page at "/", the legal pages, the cookie notice): the four product languages and Tamil. The app reads `readLang`, so a Tamil choice leaves the app in English. */
export const readSiteLangCookie = (raw: string | undefined | null): SiteLang => ((SITE_LANGS as readonly string[]).includes(raw ?? "") ? (raw as SiteLang) : "en");
