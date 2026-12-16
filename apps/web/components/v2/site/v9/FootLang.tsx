"use client";

import { saveLang } from "@/components/v2/controls/open-in-language";
import type { SiteLang } from "@/i18n/lang";

/** A language link at the foot of a page. Pressing it also remembers the choice (cookie `sme_lang`), else "/" would come back in the language picked before (site check, 11 Dec 2026). */
export function FootLang({ to, href, label, current }: { to: SiteLang; href: string; label: string; current?: boolean }) {
  return (
    <a href={href} lang={to} hrefLang={to} aria-current={current ? "true" : undefined} onClick={() => saveLang(to)}>
      {label}
    </a>
  );
}
