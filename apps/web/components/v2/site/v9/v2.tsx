import Link from "next/link";

import type { SiteLang } from "@/i18n/lang";
import type { SiteT } from "@/i18n/site";
import { DEV_GUIDE_SLUG, industryPath } from "@/lib/site/industries";
import { industryIn } from "@/lib/site/industry-words";
import picks from "@/lib/site/landing-picks.json";

import { MarkCrm, MarkForms, MarkMeta, MarkSheets, MarkWhatsApp } from "./brands";

/**
 * Landing v2 (owner's yes of 9 Dec 2026): the parts added to the home page under the hero: a picker of the kind of business (each chip opens that business's page, with its made-up example call), three short blocks
 * of what is different, a proof strip, the tools it works with, and a quiet line for developers. Server markup, no script. Nothing here says a call or WhatsApp is on today: calls and WhatsApp are "set up with you in early access".
 */
const PICKS = picks.slugs as readonly string[];

export function V9Picker({ t, lang }: { t: SiteT; lang: SiteLang }) {
  // the trade pages exist in te, hi, kn and en (not Tamil): a Tamil visitor gets the English page
  const pageLang = lang === "ta" ? "en" : lang;
  const chips = PICKS.flatMap((slug) => {
    const page = industryIn(slug, pageLang);
    return page ? [{ slug, label: page.industry.label }] : [];
  });
  return (
    <section className="sec sec-white v2-pick" id="pick" aria-labelledby="v2-pick-h">
      <div className="wrap">
        <header className="sec-head">
          <h2 id="v2-pick-h" className="sec-h2">{t("v9.v2.pick.h")}</h2>
          <p className="sec-sub">{t("v9.v2.pick.sub")}</p>
        </header>
        <ul className="v2-chips">
          {chips.map((c) => (
            <li key={c.slug}>
              <Link href={industryPath(pageLang, c.slug)} className="v2-chip" data-pick={c.slug}>{c.label}</Link>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

export function V9Why({ t }: { t: SiteT }) {
  return (
    <section className="sec sec-white v2-why" aria-labelledby="v2-why-h">
      <div className="wrap">
        <h2 id="v2-why-h" className="sr-only">{t("v9.v2.why.h")}</h2>
        <ul className="v2-why-grid">
          {([1, 2, 3] as const).map((n) => (
            <li key={n} className="v2-why-card">
              <h3>{t(`v9.v2.why.${n}.t`)}</h3>
              <p>{t(`v9.v2.why.${n}.d`)}</p>
            </li>
          ))}
        </ul>
        <ul className="v2-proof" data-part="proof">
          <li>{t("v9.v2.proof.1")}</li>
          <li>{t("v9.v2.proof.2")}</li>
        </ul>
      </div>
    </section>
  );
}

export function V9Works({ t }: { t: SiteT }) {
  const tools: { key: string; name: string; note?: string; mark: React.ReactNode }[] = [
    { key: "sheets", name: "Google Sheets", mark: <MarkSheets /> },
    { key: "zoho", name: "Zoho", mark: <MarkCrm /> },
    { key: "hubspot", name: "HubSpot", mark: <MarkCrm /> },
    { key: "whatsapp", name: "WhatsApp", note: t("v9.v2.works.setup"), mark: <MarkWhatsApp /> },
    { key: "facebook", name: t("v9.v2.works.fb"), note: t("v9.v2.works.soon"), mark: <MarkMeta /> }, // (lead ads are not open yet: the help page and the picture above say so too)
    { key: "zaps", name: "Zapier · Make · n8n", mark: <MarkForms /> },
    { key: "form", name: t("v9.v2.works.form"), mark: <MarkForms /> },
  ];
  return (
    <section className="sec sec-white v2-works" id="works" aria-labelledby="v2-works-h">
      <div className="wrap">
        <header className="sec-head">
          <h2 id="v2-works-h" className="sec-h2">{t("v9.v2.works.h")}</h2>
        </header>
        <ul className="v2-tools">
          {tools.map((x) => (
            <li key={x.key} data-tool={x.key}>
              {x.mark}
              <span>
                {x.name}
                {x.note ? <small> {x.note}</small> : null}
              </span>
            </li>
          ))}
        </ul>
        <p className="sec-sub v2-works-foot">{t("v9.v2.works.foot")}</p>
      </div>
    </section>
  );
}

export function V9Dev({ t, lang }: { t: SiteT; lang: SiteLang }) {
  return (
    <section className="sec sec-white v2-dev" aria-labelledby="v2-dev-h">
      <div className="wrap">
        <div className="v2-dev-strip" data-part="dev-strip">
          <div>
            <h2 id="v2-dev-h">{t("v9.v2.dev.h")}</h2>
            <p>{t("v9.v2.dev.d")}</p>
          </div>
          <Link href={industryPath(lang === "ta" ? "en" : lang, DEV_GUIDE_SLUG)} className="v2-dev-link" data-part="dev-guide-link">{t("v9.v2.dev.go")}</Link>
        </div>
      </div>
    </section>
  );
}
