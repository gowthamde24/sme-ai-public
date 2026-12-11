import Link from "next/link";

import type { SiteLang } from "@/i18n/lang";
import type { SiteT } from "@/i18n/site";
import { BRAND_NAME } from "@/design/brand";
import { DEV_GUIDE_SLUG, industryPath } from "@/lib/site/industries";
import { industryIn } from "@/lib/site/industry-words";
import picks from "@/lib/site/landing-picks.json";

import { MarkCrm, MarkForms, MarkMeta, MarkSheets, MarkToday, MarkUpload, MarkWhatsApp } from "./brands";

/**
 * Landing v2 (owner's yes of 9 Dec 2026): the parts added to the home page under the hero: a picker of the kind of business, three short blocks of what is different, a proof strip, what comes in and goes out, how the
 * sample voices were chosen, and a quiet line for developers. Server markup, no script. Nothing here says a call or WhatsApp is on today: calls and WhatsApp are "set up with you in early access".
 */
const PICKS = picks.slugs as readonly string[];

/**
 * Pick a kind of business and what the assistant does for it shows right there (owner, 11 Dec 2026): radios and CSS only, so no script; one is chosen to start with, so it is never empty. The sentences are the business
 * page's own (lib/site/industry-pages.json): its opening line and its last two blocks.
 */
export function V9Picker({ t, lang }: { t: SiteT; lang: SiteLang }) {
  // the trade pages exist in te, hi, kn and en (not Tamil): a Tamil visitor gets the English page
  const pageLang = lang === "ta" ? "en" : lang;
  const kinds = PICKS.flatMap((slug) => {
    const page = industryIn(slug, pageLang);
    if (!page) return [];
    const { label, sub, sections } = page.industry;
    return [{ slug, label, text: [sub, ...sections.slice(1).map((s) => s.text)].join(" ") }];
  });
  return (
    <section className="sec sec-white v2-pick" id="pick" aria-labelledby="v2-pick-h">
      <div className="wrap">
        <header className="sec-head">
          <h2 id="v2-pick-h" className="sec-h2">{t("v9.v2.pick.h")}</h2>
          <p className="sec-sub">{t("v9.v2.pick.sub")}</p>
        </header>
        <fieldset className="v2-pick-set">
          <legend className="sr-only">{t("v9.v2.pick.h")}</legend>
          <div className="v2-chips">
            {kinds.map((c, i) => (
              <label className="v2-chip" key={c.slug}>
                <input type="radio" name="v2-pick" id={`v2-pick-${i}`} className="sr-only" defaultChecked={i === 0} />
                {c.label}
              </label>
            ))}
          </div>
          {kinds.map((c, i) => (
            <div className="v2-pick-panel" data-i={i} key={c.slug}>
              <h3 lang={pageLang}>{c.label}</h3>
              <p lang={pageLang}>{c.text}</p>
              <p className="v2-pick-links">
                <Link href={industryPath(pageLang, c.slug)} data-pick={c.slug}>{t("v9.v2.pick.page")}</Link>
                <Link href={`${industryPath(pageLang, c.slug)}#example-call`} data-call={c.slug}>{t("v9.v2.pick.call")}</Link>
              </p>
            </div>
          ))}
        </fieldset>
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

/** What comes in, us in the middle, what goes out (owner, 11 Dec 2026). A part that is not open yet says "(soon)"; WhatsApp is set up with you. */
export function V9Works({ t }: { t: SiteT }) {
  type Tool = { key: string; name: string; note?: string; soon?: boolean; mark: React.ReactNode };
  const sides: { key: "in" | "out"; head: string; tools: Tool[] }[] = [
    {
      key: "in",
      head: t("v9.how.3"),
      tools: [
        { key: "form", name: t("v9.how.4"), mark: <MarkForms /> },
        { key: "sheets", name: t("v9.how.7"), mark: <MarkSheets /> },
        { key: "uploads", name: t("v9.how.6"), mark: <MarkUpload /> },
        { key: "facebook", name: t("v9.v2.works.fb"), note: t("v9.v2.works.soon"), soon: true, mark: <MarkMeta /> }, // (lead ads are not open yet: the help page says so)
      ],
    },
    {
      key: "out",
      head: t("v9.how.10"),
      tools: [
        { key: "today", name: t("v9.how.11"), mark: <MarkToday /> },
        { key: "whatsapp", name: "WhatsApp", note: t("v9.v2.works.setup"), mark: <MarkWhatsApp /> },
        { key: "sheets-out", name: t("v9.how.13"), mark: <MarkSheets /> },
        { key: "crm", name: t("v9.how.12"), mark: <MarkCrm /> },
      ],
    },
  ];
  const side = (s: (typeof sides)[number]) => (
    <div className="v2-side" data-side={s.key}>
      <h3>{s.head}</h3>
      <ul className="v2-tools">
        {s.tools.map((x) => (
          <li key={x.key} data-tool={x.key} className={x.soon ? "is-soon" : undefined}>
            {x.mark}
            <span>
              {x.name}
              {x.note ? <small> {x.note}</small> : null}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
  return (
    <section className="sec sec-white v2-works" id="works" aria-labelledby="v2-works-h">
      <div className="wrap">
        <header className="sec-head">
          <h2 id="v2-works-h" className="sec-h2">{t("v9.v2.works.h")}</h2>
        </header>
        <div className="v2-flow">
          {side(sides[0])}
          <span className="v2-arrow" aria-hidden="true">→</span>
          <div className="v2-hub">{BRAND_NAME}</div>
          <span className="v2-arrow" aria-hidden="true">→</span>
          {side(sides[1])}
        </div>
        <p className="sec-sub v2-works-foot" data-tool="zaps">{t("v9.v2.works.dev")}</p>
        <p className="sec-sub v2-works-foot">{t("v9.v2.works.foot")}</p>
      </div>
    </section>
  );
}

/** How the sample calls' voices were chosen (owner, 11 Dec 2026). Only what the audition folders show; drawn only under the sample calls themselves. */
export function V9Chose({ t }: { t: SiteT }) {
  return (
    <section className="sec sec-soft v2-chose" aria-labelledby="v2-chose-h">
      <div className="wrap">
        <header className="sec-head">
          <p className="sec-eye">{t("v9.chose.eye")}</p>
          <h2 id="v2-chose-h" className="sec-h2">{t("v9.chose.h")}</h2>
        </header>
        <ul className="v2-why-grid v2-chose-grid">
          {([1, 2, 3, 4] as const).map((n) => (
            <li key={n} className="v2-why-card">
              <h3>{t(`v9.chose.${n}.t`)}</h3>
              <p>{t(`v9.chose.${n}.d`)}</p>
            </li>
          ))}
        </ul>
        <p className="vnote">{t("v9.chose.foot")}</p>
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
