"use client";

import { openInLanguage, saveLang } from "@/components/v2/controls/open-in-language";
import type { SiteLang } from "@/i18n/lang";
import { SITE_LANGUAGE_NAMES, isSiteLang, shownLangs } from "@/i18n/site-lang";

/**
 * The language picker of the home page's header (owner, 9 Dec 2026; it was a label that could not be pressed): the page's own language, and a native list of the others, each in its own script. A choice is
 * remembered (cookie `sme_lang`) and opens this page in that language. `hrefs` comes from the server.
 */
export function LangPicker({ lang, label, hrefs }: { lang: SiteLang; label: string; hrefs: Readonly<Partial<Record<SiteLang, string>>> }) {
  return (
    <label className="lang-chip">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18" />
      </svg>
      <span className="lang-name" aria-hidden="true">
        {SITE_LANGUAGE_NAMES[lang].native}
      </span>
      <select
        aria-label={label}
        defaultValue={lang}
        onChange={(e) => {
          const next = e.target.value;
          if (!isSiteLang(next)) return;
          saveLang(next);
          openInLanguage(hrefs[next]);
        }}
      >
        {shownLangs(lang).map((l) => (
          <option key={l} value={l} lang={l}>
            {SITE_LANGUAGE_NAMES[l].native}
          </option>
        ))}
      </select>
    </label>
  );
}
