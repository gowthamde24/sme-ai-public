import Link from "next/link";
import type { ReactNode } from "react";

import type { SiteLang } from "@/i18n/lang";
import { legalT } from "@/i18n/legal";

import { sitePath } from "@/lib/site/paths";

import { CookieSettingsLink } from "./CookieSettingsLink";

type LegalHref = "/privacy" | "/terms" | "/data-deletion";
/** The link a legal row draws. The default is a plain link; the public site and the sign-in pages pass `LegalLink`, which keeps the visitor's language (a small client part the signed-in app does not need: the app
 * already has its language cookie, and leaving it out keeps the app's first script the same size). */
export type LegalAnchor = (p: { lang: SiteLang; href: LegalHref; className?: string; children: ReactNode }) => ReactNode;
const PlainLink: LegalAnchor = ({ href, className, children }) => (
  <Link prefetch={false} href={href} className={className}>
    {children}
  </Link>
);

const row = "inline-flex min-h-11 min-w-11 items-center rounded-md px-1 text-sm font-medium text-ink hover:underline";

/**
 * Privacy Policy, Terms, Data deletion, Contact (not in the public site's footer, which lists it already) and Cookie settings (jobs BH, DB): the legal links of every footer (landing page, sign-in and legal pages, the app). Words in the visitor's language; the legal pages open in it too (LegalLink).
 * `direction="column"` is the stacked list of the landing footer; the default is one row that wraps.
 */
export function LegalLinks({ lang, direction = "row", className, contact = true, linkClass = row, Anchor = PlainLink }: { lang: SiteLang; /** see LegalAnchor */ Anchor?: LegalAnchor; direction?: "row" | "column"; className?: string; contact?: boolean; /** A footer that sets its own link style (the landing v2 footer: the column's muted links, on the same edge). */ linkClass?: string }) {
  const t = legalT(lang); // (Tamil has no legal words: English labels, marked as English)
  const textLang = lang === "ta" ? "en" : lang;
  return (
    <nav aria-label={t("legal.foot.label")} lang={textLang} className={className}>
      <ul className={direction === "column" ? "flex flex-col" : "flex flex-wrap items-center gap-x-4"}>
        <li>
          <Anchor lang={lang} href="/privacy" className={linkClass}>
            {t("legal.privacy.name")}
          </Anchor>
        </li>
        <li>
          <Anchor lang={lang} href="/terms" className={linkClass}>
            {t("legal.terms.name")}
          </Anchor>
        </li>
        <li>
          <Anchor lang={lang} href="/data-deletion" className={linkClass}>
            {t("legal.deletion.name")}
          </Anchor>
        </li>
        {contact ? (
          <li>
            <Link prefetch={false} href={sitePath(lang, { kind: "page", page: "contact" })} className={linkClass}>
              {t("legal.contact.name")}
            </Link>
          </li>
        ) : null}
        <li>
          <CookieSettingsLink label={t("legal.cookies.link")} className={linkClass} />
        </li>
      </ul>
    </nav>
  );
}
