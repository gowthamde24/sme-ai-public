"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { keepLang } from "@/components/v2/controls/open-in-language";
import type { SiteLang } from "@/i18n/lang";

/**
 * A link to a legal page. Those pages have one address for every language and follow the language cookie, which a visitor who came straight to /te, /hi or /kn does not have yet: pressing the link saves the
 * language of the page they are reading, so the legal page opens in it (site audit, 22 Dec 2026).
 */
export function LegalLink({ lang, href, className, children }: { lang: SiteLang; href: "/privacy" | "/terms" | "/data-deletion"; className?: string; children: ReactNode }) {
  return (
    <Link prefetch={false} href={href} className={className} onClick={() => keepLang(lang)}>
      {children}
    </Link>
  );
}
