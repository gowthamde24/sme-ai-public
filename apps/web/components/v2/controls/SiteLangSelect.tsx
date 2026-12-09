"use client";

import { Globe } from "lucide-react";
import { useState } from "react";

import { control } from "@/components/v2/landing/ui";
import { openInLanguage, saveLang } from "@/components/v2/controls/open-in-language";
import { LANGS, type SiteLang } from "@/i18n/lang";
import { SITE_LANGUAGE_NAMES, isSiteLang } from "@/i18n/site-lang";

/**
 * The language control. It writes the functional cookie `sme_lang` and asks the server to draw the page again, in full (open-in-language.ts); the
 * response is already in the chosen language (no client-side dictionary, no flash). `label` comes from the server.
 */
export function SiteLangSelect({ lang, label, hrefs, langs = LANGS, compact = false }: { /** In a header bar: on a phone the globe alone (the list opens on a press). */ compact?: boolean; lang: SiteLang; label: string; /** The languages offered: the product's four by default, the public site (and its legal pages) adds Tamil. */ langs?: readonly SiteLang[]; /** On a page of the public site (job CM): the address of THIS page in each language ("/pricing", "/te/pricing"); the choice goes there. */ hrefs?: Readonly<Record<SiteLang, string>> }) {
  const [value, setValue] = useState<SiteLang>(lang);
  return (
    <label className="relative inline-flex items-center">
      <span className="sr-only">{label}</span>
      <Globe className={`pointer-events-none absolute size-4 text-muted sm:left-3 ${compact ? "left-3.5" : "left-2.5"}`} aria-hidden="true" />
      <select
        value={value}
        onChange={(e) => {
          const next: SiteLang = isSiteLang(e.target.value) && langs.includes(e.target.value) ? e.target.value : "en";
          setValue(next);
          saveLang(next);
          openInLanguage(hrefs?.[next]);
        }}
        className={`${control} shrink-0 appearance-none pl-8 pr-2 text-sm font-medium sm:pl-9 sm:pr-3 ${compact ? "max-sm:w-11 max-sm:min-w-0 max-sm:px-0 max-sm:text-transparent [&_option]:text-ink" : ""}`}
      >
        {langs.map((l) => (
          <option key={l} value={l}>
            {SITE_LANGUAGE_NAMES[l].native}
          </option>
        ))}
      </select>
    </label>
  );
}
