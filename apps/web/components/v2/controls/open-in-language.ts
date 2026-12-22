import type { SiteLang } from "@/i18n/lang";
import { LANG_COOKIE, serializePreference } from "@/i18n/preferences";

/** Saves the visitor's choice in the functional cookie `sme_lang` (the public site and the legal pages; the app has its own control, LangSelect). */
export function saveLang(next: SiteLang): void {
  document.cookie = serializePreference(LANG_COOKIE, next, window.location.protocol === "https:");
}

/**
 * Before a legal page opens (one address for every language, drawn in the cookie's language): keeps the language of the page the visitor is reading. An English page saves nothing: the English pages are also what a
 * visitor with another saved language sees at an address without a prefix, and the choice they made stays.
 */
export function keepLang(lang: string): void {
  if (lang === "te" || lang === "hi" || lang === "kn" || lang === "ta") saveLang(lang);
}

/** The id of the part of the page the visitor is reading (empty at the top), so the other language opens at the same place. */
function placeOnPage(): string {
  if (window.scrollY < 200) return "";
  let at = "";
  for (const el of document.querySelectorAll<HTMLElement>("main section[id]")) if (el.getBoundingClientRect().top <= window.innerHeight / 3) at = el.id;
  return at ? `#${at}` : "";
}

/**
 * Draws the page again in the chosen language, at `address` (this page in that language) or at the same address (the cookie decides). A FULL load on purpose: <html lang>, the cookie notice and the fonts
 * are drawn by the server's outer frame, which a client-side move would leave in the old language. The same address keeps the scroll by itself; another one gets the section the visitor was reading.
 */
export function openInLanguage(address?: string): void {
  if (!address || new URL(address, window.location.href).pathname === window.location.pathname) return window.location.reload();
  window.location.assign(`${address}${placeOnPage()}`);
}
