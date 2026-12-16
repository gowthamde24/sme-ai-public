import Link from "next/link";

import "@/design/v9.css";

import { JsonLd } from "@/components/v2/site/JsonLd";
import type { SiteT } from "@/i18n/site";
import { BRAND_NAME } from "@/design/brand";
import { PUBLIC_URL } from "@/lib/seo/site";
import { industryPath, INDUSTRY_LANGS, INDUSTRY_PAGES, type IndustryLang, type IndustryPageSpec } from "@/lib/site/industries";
import { industryIn, INDUSTRY_UI_EN, type IndustryUi } from "@/lib/site/industry-words";

import { V9Cta, V9Ftr, V9Hdr } from "./generated";

/**
 * An industry page (`/for/<industry>`, and `/te|hi|kn/for/<industry>`; flag INDUSTRY_PAGES): in the look of the home page (design/v9.css, every rule under `.v9`): the home page's header and footer, ONE honest headline and sentence with the
 * ONE call to action, three plain sections, a made-up example call (said so), the pricing line and the home page's closing card (the same action). No customer claims, no numbers that are not the plans'.
 * The in-page links of the header and footer go to the home page's sections.
 */
export function IndustryPage({ industry, t, lang = "en", ui = INDUSTRY_UI_EN, start }: { industry: IndustryPageSpec; t: SiteT; lang?: IndustryLang; ui?: IndustryUi; /** after LAUNCH: the sign-up address every join button goes to */ start?: string }) {
  const call = industry.call;
  const home = lang === "en" ? "/" : `/${lang}`;
  const hrefs = Object.fromEntries(INDUSTRY_LANGS.map((l) => [l, industryPath(l, industry.slug)]));
  return (
    <div className="v9 ind" data-part="industry-page" data-industry={industry.slug}>
      <V9Hdr t={t} lang={lang} hrefs={hrefs} home={home} start={start} />
      <main id="main">
        <section className="hero ind-hero" id="hero">
          <div className="wrap">
            <div className="hero-top">
              <div className="eyebrow-pill">
                <span data-part="industry-label">{industry.label}</span>
              </div>
              <h1>{industry.headline}</h1>
              <p className="hero-sub">{industry.sub}</p>
              <div className="hero-acts">
                <a href={start ?? "#early-access"} className="btn-primary" data-part="hero-cta">
                  {t("v9.hero.5")}
                </a>
              </div>
              <div className="hero-trust">
                <p className="hero-trust-main" data-part="setup-notice">
                  {t("v9.setup.notice")}
                </p>
              </div>
            </div>
          </div>
        </section>

        <section className="sec sec-white" aria-label={industry.label}>
          <div className="wrap">
            <ul className="ind-points" data-part="industry-sections">
              {industry.sections.map((s) => (
                <li key={s.title}>
                  <h2 className="ind-h">{s.title}</h2>
                  <p className="ind-p">{s.text}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="sec" id="example-call" aria-labelledby="ind-call-h">
          <div className="wrap">
            <div className="ind-call" data-part="sample-call">
              <h2 id="ind-call-h" className="ind-call-h">
                {ui.callTitle}
              </h2>
              <p className="ind-call-note">{ui.callNote}</p>
              <ol className="ind-turns">
                {call.map((line, i) => (
                  <li key={i} data-who={i % 2 === 0 ? "caller" : "assistant"}>
                    <b>{i % 2 === 0 ? ui.caller : ui.assistant}</b>
                    <span>{line}</span>
                  </li>
                ))}
              </ol>
            </div>
            <p className="ind-price" data-part="pricing-line">
              {ui.pricingLine}
            </p>
          </div>
        </section>

        {/* every kind of business can be reached from every one (site check, 11 Dec 2026: ten of the pages had no link anywhere) */}
        <nav className="sec sec-white v2-pick" aria-labelledby="ind-all-h" data-part="all-industries">
          <div className="wrap">
            <h2 id="ind-all-h" className="ind-call-h">{t("v9.ftr.6")}</h2>
            <ul className="v2-chips">
              {INDUSTRY_PAGES.filter((p) => p.slug !== industry.slug).map((p) => (
                <li key={p.slug}>
                  <Link href={industryPath(lang, p.slug)} className="v2-chip">{industryIn(p.slug, lang)?.industry.label ?? p.label}</Link>
                </li>
              ))}
            </ul>
          </div>
        </nav>

        <V9Cta t={t} lang={lang} start={start} />
      </main>
      <V9Ftr t={t} lang={lang} home={home} />
      <JsonLd
        data={{
          "@context": "https://schema.org",
          "@type": "SoftwareApplication",
          name: `${BRAND_NAME}: ${industry.label}`,
          applicationCategory: "BusinessApplication",
          operatingSystem: "Web",
          url: `${PUBLIC_URL}${industryPath(lang, industry.slug)}`,
          description: industry.metaDescription,
          inLanguage: ["en-IN", "te-IN", "hi-IN", "kn-IN"],
        }}
      />
    </div>
  );
}
