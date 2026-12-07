import Link from "next/link";

import type { SiteLang } from "@/i18n/lang";
import type { SiteT } from "@/i18n/site";
import { industryPages } from "@/lib/screens/flag";
import { INDUSTRY_PAGES } from "@/lib/site/industries";
import { SITE_PACKS, textIn } from "@/lib/site/packs";
import { sitePath } from "@/lib/site/paths";

const link = "inline-flex min-h-11 items-center underline-offset-4 hover:underline";

/**
 * The links to the pages made for one kind of business, in the footers (the site audit of 7 Dec 2026: nothing linked to them). The three business-type pages exist in every language; the trade pages (/for/…) are English only and
 * behind INDUSTRY_PAGES, so they are listed on the English pages. Server markup only.
 */
export function BusinessLinks({ t, lang, className }: { t: SiteT; lang: SiteLang; className?: string }) {
  const trades = lang === "en" && industryPages() ? INDUSTRY_PAGES : [];
  return (
    <nav aria-label={t("ld.biz.title")} data-part="business-links" className={className}>
      <p className="m-0 text-sm font-semibold">{t("ld.biz.title")}</p>
      <ul className="m-0 flex list-none flex-wrap gap-x-5 p-0 text-sm">
        {SITE_PACKS.map((p) => (
          <li key={p.slug}>
            <Link href={sitePath(lang, { kind: "pack", slug: p.slug })} className={link} prefetch={false}>
              {textIn(p.names, lang)}
            </Link>
          </li>
        ))}
        {trades.map((i) => (
          <li key={i.slug}>
            <Link href={`/for/${i.slug}`} className={link} prefetch={false}>
              {i.label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
