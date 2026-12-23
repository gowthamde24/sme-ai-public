// GENERATED ONCE from mocks/landing-v9/index.html by tools/c2-v9-convert.py (23 Nov 2026), then edited by hand. Server components: the words come from the string store (v9.*), the interactive parts are the islands in ./islands.
import { WaitlistForm as LazyWaitlistForm } from "@/components/v2/site/LazyIslands";
import { hasWaitlist, waitlistWords, type WaitlistAction } from "@/components/v2/site/WaitlistSection";
import { turnstileSiteKey } from "@/lib/security/turnstile";
import { SITE_PACKS, textIn } from "@/lib/site/packs";
import { WAITLIST_FORM_LANGS, WAITLIST_LANG_NAMES } from "@/lib/waitlist/types";
import Link from "next/link";

import { CookieSettingsLink } from "@/components/v2/legal/CookieSettingsLink";
import type { SiteLang } from "@/i18n/lang";
import { legalT } from "@/i18n/legal";
import type { SiteT } from "@/i18n/site";
import { SITE_LANGUAGE_NAMES } from "@/i18n/site-lang";
import { BRAND_NAME } from "@/design/brand";
import { ADDRESSES, BUSINESS_FACTS, DOMAIN } from "@/lib/site/business";
import { loginHref } from "@/lib/site/login-url";
import { developerDocs, industryPages } from "@/lib/screens/flag";
import { devDocsIn, devDocsPath } from "@/lib/site/dev-docs";
import { industryPath, type IndustryLang } from "@/lib/site/industries";
import picks from "@/lib/site/landing-picks.json";
import { landingSamples } from "@/lib/site/landing-samples";
import { sitePath } from "@/lib/site/paths";

import { Faq, HowDemo, JobsDemo, Phone, TryIt, Voices } from "./islands";
import { FootLang } from "./FootLang";
import { LangPicker } from "./LangPicker";
import { NavMenu } from "./NavMenu";
import { PriceCards } from "./price-cards";

/** A utility page's own links: pricing and contact are pages there; `more` are the pages the home page's footer has no line for; `cta` is that page's one button (sign up where the app is open). */
export type SitePages = { pricing: string; contact: string; more?: readonly { href: string; label: string }[]; cta?: { href: string; label: string; short: string } };

/** The footer's language list; its kinds of business are data (lib/site/landing-picks.json). */
const FOOT_LANGS = [["te", "v9.ftr.13"], ["hi", "v9.ftr.14"], ["kn", "v9.ftr.15"], ["en", "v9.ftr.16"]] as const;

export function V9Hdr({ t, lang, hrefs, home = "", pages, start }: { /** after LAUNCH: the sign-up address the header button goes to */ start?: string; t: SiteT; lang: SiteLang; /** this page in each language: where the picker goes */ hrefs: Readonly<Partial<Record<SiteLang, string>>>; /** "/" on a page that is not the home page: the in-page links then go to the home page's sections */ home?: string; /** on a utility page, "Pricing" and "Contact" open their own pages */ pages?: SitePages }) {
  // the header's links, once: the wide header shows them in a row, a narrow one behind the menu button (S1, 16 Dec 2026)
  const links = [
    { href: `${home}#how`, label: t("v9.hdr.3") },
    { href: `${home}#finder`, label: t("v9.hdr.4") },
    ...(landingSamples().length > 0 ? [{ href: `${home}#sample-calls`, label: t("v9.hdr.5") }] : []),
    { href: pages?.pricing ?? `${home}#pricing`, label: t("v9.hdr.6") },
    { href: pages?.contact ?? `${home}#contact`, label: t("v9.hdr.7") },
  ];
  return (
    <header className="hdr">
      <div className="hdr-in">
        <a href={pages ? home : `${home}#hero`} className="brand">
          <svg className="mark" width="28" height="28" viewBox="0 0 96 96" aria-hidden="true" fill="none" strokeWidth="18" strokeLinecap="round">
            <path d="M23 23h28" stroke="#c2410c" />
            <path d="M23 48h50" stroke="#16181d" />
            <path d="M45 73h28" stroke="#c2410c" strokeOpacity=".55" />
          </svg>
          <span>
            {t("v9.hdr.1")}
          </span>
        </a>
        <nav className="nav" aria-label={t("v9.hdr.2")}>
          {links.map((l) => (
            <a key={l.href} href={l.href}>
              {l.label}
            </a>
          ))}
        </nav>
        <div className="hdr-acts">
          <LangPicker lang={lang} label={t("lang.label")} hrefs={hrefs} />
          <a href={loginHref()} className="hdr-login">
            {t("h2.nav.login")}
          </a>
          <a href={start ?? pages?.cta?.href ?? `${home}#early-access`} className="hdr-cta">
            {/* a phone has room for one word beside the picker and "Log in" */}
            <span className="cta-long">{pages?.cta?.label ?? t("v9.hdr.9")}</span>
            <span className="cta-short">{pages?.cta?.short ?? t("v9.hdr.9.short")}</span>
          </a>
          <NavMenu label={t("nav.menu")} links={links} />
        </div>
      </div>
    </header>
  );
}

/**
 * Inside the app (owner, 11 Dec 2026: the drawn window was not good): no browser frame and no menu, only the two things that matter, as the app draws them: the command box in Today's dark band, where an idea is
 * picked, and the plan it makes, which waits for the owner's approval. Made-up business.
 */
export function V9Try({ t }: { t: SiteT }) {
  return (
    <section className="sec sec-soft" id="try-it">
      <div className="wrap">
        <header className="sec-head">
          <h2 className="sec-h2">
            {t("v9.try.2")}
          </h2>
          <p className="sec-sub">
            {t("v9.try.3")}
          </p>
        </header>
        <div className="try9" data-part="app-window">
          <TryIt t={t} />
        </div>
      </div>
    </section>
  );
}

export function V9How({ t, lang }: { t: SiteT; lang: SiteLang }) {
  return (
    <section className="sec sec-soft" id="how">
      <div className="wrap">
        <header className="sec-head">
          <h2 className="sec-h2">
            {t("v9.how.2")}
          </h2>
        </header>
        <HowDemo t={t} lang={lang} />
      </div>
    </section>
  );
}

export function V9Finder({ t }: { t: SiteT }) {
  return (
    <section className="sec sec-white" id="finder">
      <div className="wrap">
        <header className="sec-head">
          <p className="sec-eye">
            <span className="badge9">{t("v9.finder.badge")}</span>
          </p>
          <h2 className="sec-h2">
            {t("v9.finder.2")}
          </h2>
          <p className="sec-sub">
            {t("v9.finder.3")}
          </p>
        </header>
        <div className="lf">
          <div className="lf-map">
            <svg className="lf-streets" viewBox="0 0 1060 540" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
              <g fill="none" stroke="#dfe3ea" strokeWidth="10" strokeLinecap="round">
                <path d="M-20 120 C 220 150 380 60 620 110 S 900 190 1100 120" />
                <path d="M-20 420 C 200 380 420 470 640 420 S 920 380 1100 450" />
                <path d="M180 -20 C 210 180 150 330 220 560" />
                <path d="M520 -20 C 470 160 560 330 500 560" />
                <path d="M820 -20 C 860 200 770 350 840 560" />
              </g>
              <g fill="none" stroke="#eceff4" strokeWidth="5">
                <path d="M-20 270 C 260 290 420 230 700 280 S 960 300 1100 260" />
                <path d="M350 -20 C 330 200 380 330 330 560" />
                <path d="M690 -20 C 720 160 660 330 720 560" />
              </g>
            </svg>
            <span className="lf-ring lf-r3"></span>
            <span className="lf-ring lf-r2"></span>
            <span className="lf-ring lf-r1"></span>
            <span className="lf-sweep"></span>
            <span className="lf-me"></span>
            <span className="lf-me-l">
              {t("v9.finder.4")}
            </span>
            <div className="lf-pin p1">
              <i></i>
              <span>
                {t("v9.finder.5")}
              </span>
            </div>
            <div className="lf-pin p2">
              <i></i>
              <span>
                {t("v9.finder.6")}
              </span>
            </div>
            <div className="lf-pin p3">
              <i></i>
              <span>
                {t("v9.finder.7")}
              </span>
            </div>
            <div className="lf-pin p4">
              <i></i>
              <span>
                {t("v9.finder.8")}
              </span>
            </div>
          </div>
          <div className="lf-result">
            <small>
              {t("v9.finder.9")}
            </small>
            <h3>
              {t("v9.finder.10")}
            </h3>
            <p>
              {t("v9.finder.11")}
            </p>
            <div className="btns">
              <span className="b1">
                {t("v9.finder.12")}
              </span>
              <span className="b2">
                {t("v9.finder.13")}
              </span>
            </div>
            <p className="sample">
              {t("v9.finder.14")}
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}

export function V9Voices({ t, lang }: { t: SiteT; lang: SiteLang }) {
  return (
    <section className="sec sec-soft" id="voices">
      <div className="wrap">
        <header className="sec-head">
          <p className="sec-eye">
            {t("v9.voices.1")}
          </p>
          <h2 className="sec-h2">
            {t("v9.voices.2")}
          </h2>
        </header>
        <Voices t={t} lang={lang} />
        <p className="vnote">
          {t("v9.voices.3")}
        </p>
      </div>
    </section>
  );
}

export function V9Jobs({ t }: { t: SiteT }) {
  return (
    <section className="sec sec-white" id="jobs">
      <div className="wrap">
        <header className="sec-head">
          <h2 className="sec-h2">
            {t("v9.jobs.2")}
          </h2>
        </header>
        <JobsDemo t={t} />
      </div>
    </section>
  );
}

export function V9Wit({ t, lang }: { t: SiteT; lang: SiteLang }) {
  return (
    <section className="sec sec-soft">
      <div className="wrap">
        <header className="sec-head">
          <h2 className="sec-h2">
            {t("v9.wit.2")}
          </h2>
          <p className="sec-sub">
            {t("v9.wit.3")}
          </p>
        </header>
        <div className="wit">
          <svg viewBox="0 0 1060 640" aria-hidden="true">
            <defs>
              <linearGradient id="bg" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="1060" y2="0">
                <stop offset="0" stopColor="#c2410c" />
                <stop offset="1" stopColor="#fdba74" />
              </linearGradient>
            </defs>
            <path className="beam" d="M292 84 C 365 84 345 205 412 235" />
            <path className="beam" d="M292 305 L 412 305" />
            <path className="beam" d="M292 527 C 365 527 345 405 412 375" />
            <path className="beam" d="M768 84 C 695 84 715 205 648 235" />
            <path className="beam" d="M768 305 L 648 305" />
            <path className="beam" d="M768 527 C 695 527 715 405 648 375" />
          </svg>
          <Phone t={t} lang={lang} id="ph-wit" still={true} />
          <div className="wc c1">
            <span className="ic g">
              <svg className="ico" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M4 5h16v11H9l-5 4z" />
              </svg>
            </span>
            <div>
              <small>
                {t("v9.wit.4")}
              </small>
              <strong>
                {t("v9.wit.5")}
              </strong>
            </div>
          </div>
          <div className="wc c2">
            <span className="ic ">
              <svg className="ico" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <rect x="4" y="5" width="16" height="15" rx="2" />
                <path d="M4 10h16M8 3v4M16 3v4" />
              </svg>
            </span>
            <div>
              <small>
                {t("v9.wit.6")}
              </small>
              <strong>
                {t("v9.wit.7")}
              </strong>
            </div>
          </div>
          <div className="wc c3">
            <span className="ic n">
              <svg className="ico" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01" />
              </svg>
            </span>
            <div>
              <small>
                {t("v9.wit.8")}
              </small>
              <strong>
                {t("v9.wit.9")}
              </strong>
            </div>
          </div>
          <div className="wc c4">
            <span className="ic ">
              <svg className="ico" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <circle cx="12" cy="12" r="9" />
                <path d="M12 7v5l3 2" />
              </svg>
            </span>
            <div>
              <small>
                {t("v9.wit.10")}
              </small>
              <strong>
                {t("v9.wit.11")}
              </strong>
            </div>
          </div>
          <div className="wc c5">
            <span className="ic n">
              <svg className="ico" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M6 17v-6a6 6 0 1 1 12 0v6l2 2H4z" />
                <path d="M10 21h4" />
              </svg>
            </span>
            <div>
              <small>
                {t("v9.wit.12")}
              </small>
              <strong>
                {t("v9.wit.13")}
              </strong>
            </div>
          </div>
          <div className="wc c6">
            <span className="ic n">
              <svg className="ico" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <rect x="4" y="4" width="16" height="16" rx="2" />
                <path d="M4 10h16M4 15h16M10 4v16" />
              </svg>
            </span>
            <div>
              <small>
                {t("v9.wit.14")}
              </small>
              <strong>
                {t("v9.wit.15")}
              </strong>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

export function V9Guard({ t }: { t: SiteT }) {
  return (
    <section className="sec sec-white">
      <div className="wrap">
        <header className="sec-head">
          <h2 className="sec-h2">
            {t("v9.guard.2")}
          </h2>
        </header>
        <div className="g8">
          <article className="gt a">
            <h3>
              {t("v9.guard.3")}
            </h3>
            <p>
              {t("v9.guard.4")}
            </p>
            <div className="consent">
              <div className="m cu">
                {t("v9.guard.5")}
              </div>
              <div className="cc-wrap">
                <div className="cc">
                  <i></i>
                  {t("v9.guard.6")}
                  <em>
                    {t("v9.guard.7")}
                  </em>
                </div>
                {/* the same card after the STOP reply, struck through: a second layer that appears over the first (no colour is animated) */}
                <div className="cc cc-x" aria-hidden="true">
                  <i></i>
                  {t("v9.guard.6")}
                  <em>
                    {t("v9.guard.7")}
                  </em>
                </div>
              </div>
              <div className="m cs">
                {t("v9.guard.8")}
              </div>
            </div>
          </article>
          <article className="gt b">
            <h3>
              {t("v9.guard.9")}
            </h3>
            <p>
              {t("v9.guard.10")}
            </p>
            <div className="kyc">
              <div className="kyc-num">
                <small>
                  {t("v9.guard.13")}
                </small>
                {t("v9.guard.14")}
              </div>
            </div>
            <p className="kyc-note">
              {t("v9.guard.landline")}
            </p>
          </article>
          <article className="gt c">
            <h3>
              {t("v9.guard.15")}
            </h3>
            <p>
              {t("v9.guard.16")}
            </p>
            <div className="dial">
              <svg viewBox="0 0 150 150" aria-hidden="true">
                <circle cx="75" cy="75" r="62" fill="none" stroke="#e8eaf0" strokeWidth="14" />
                <path d="M31.2 31.2 A62 62 0 0 1 118.8 118.8" fill="none" stroke="#0b1020" strokeWidth="14" strokeLinecap="round" />
                <text x="75" y="75" textAnchor="middle" dominantBaseline="central" fontSize="22" fill="#0b1020" fontFamily="inherit">
                  {"☾"}
                </text>
              </svg>
              <svg className="hand" viewBox="0 0 150 150" aria-hidden="true">
                <line x1="75" y1="49" x2="75" y2="21" stroke="#f97316" strokeWidth="3" strokeLinecap="round" />
                <circle cx="75" cy="15" r="6" fill="#f97316" />
              </svg>
            </div>
            <div className="dial-c">
              {t("v9.guard.18")}
            </div>
          </article>
          <article className="gt d">
            <h3>
              {t("v9.guard.19")}
              {" "}
              <span className="tag-ex">
                {t("v9.guard.20")}
              </span>
            </h3>
            <p>
              {t("v9.guard.21")}
            </p>
            <ol className="tl" data-part="retry-steps">
              {(["1", "2", "3"] as const).map((n) => (
                <li key={n}>
                  <i aria-hidden="true" />
                  <b>{t(`v9.guard.t${n}.time` as "v9.guard.t1.time")}</b>
                  <span>{t(`v9.guard.t${n}.what` as "v9.guard.t1.what")}</span>
                </li>
              ))}
            </ol>
          </article>
          <article className="gt e">
            <h3>
              {t("v9.guard.25")}
            </h3>
            <div className="lim">
              <span>
                {t("v9.guard.26")}
              </span>
              <span>
                {t("v9.guard.27")}
              </span>
              <span>
                {t("v9.guard.28")}
              </span>
            </div>
          </article>
        </div>
      </div>
    </section>
  );
}

/** Pricing (owner, 11 Dec 2026, second round): the two cards of ./price-cards. */
export function V9Pricing({ t, lang, start = "#early-access" }: { t: SiteT; lang: SiteLang; start?: string }) {
  return (
    <section className="sec sec-white" id="pricing">
      <div className="wrap">
        <header className="sec-head">
          <h2 className="sec-h2">
            {t("v9.pricing.2")}
          </h2>
        </header>
        <PriceCards t={t} start={{ href: start, label: t("v9.pricing.12") }} talk={sitePath(lang, { kind: "page", page: "contact" })} />
      </div>
    </section>
  );
}

export function V9Faq({ t }: { t: SiteT }) {
  return (
    <section className="sec sec-white" id="faq">
      <div className="wrap">
        <header className="sec-head">
          <h2 className="sec-h2">
            {t("v9.faq.2")}
          </h2>
        </header>
        <Faq t={t} />
      </div>
    </section>
  );
}

export function V9Cta({ t, lang, waitlist, start }: { t: SiteT; lang: SiteLang; waitlist?: WaitlistAction; /** after LAUNCH: the sign-up address (no form, no early-access mail) */ start?: string }) {
  const form = !start && hasWaitlist(waitlist);
  return (
    <section className="sec sec-white" id="early-access">
      <div className="wrap">
        <div className="cta-card" id="contact">
          <h2>
            {t("v9.cta.1")}
            <br />
            {t("v9.cta.2")}
          </h2>
          <div className="cta-acts">
            {form ? (
              <div className="cta-form" data-part="early-access-form">
                <LazyWaitlistForm lang={lang} types={SITE_PACKS.map((p) => ({ slug: p.slug, name: textIn(p.names, lang) })).concat([{ slug: "other", name: t("contact.type.other") }])} langs={WAITLIST_FORM_LANGS.map((code) => ({ code, name: WAITLIST_LANG_NAMES[code] }))} words={waitlistWords(t)} turnstile={turnstileSiteKey()} action={waitlist} privacyHref="/privacy" />
              </div>
            ) : start ? (
              <a href={start} className="btn-primary" data-part="start-free">
                {t("v9.cta.3")}
              </a>
            ) : (
              <a href={`mailto:${ADDRESSES.support}?subject=Early%20access`} className="btn-primary">
                {t("v9.cta.3")}
              </a>
            )}
            <p className="cta-wa">
              {t("v9.cta.4")}
              {" "}
              <a href={`mailto:${ADDRESSES.support}`}>
                {ADDRESSES.support}
              </a>
            </p>
            <p className="cta-honest">
              {t("v9.cta.6")}
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}

export function V9Ftr({ t, lang, home = "", pages, hrefs }: { t: SiteT; lang: SiteLang; /** "/" on a page that is not the home page */ home?: string; pages?: SitePages; /** this page in each language, for the language names at the foot (else the home page in it) */ hrefs?: Readonly<Partial<Record<SiteLang, string>>> }) {
  const legal = legalT(lang === "ta" ? "en" : lang);
  const trade: IndustryLang = lang === "ta" ? "en" : lang; // the trade pages have no Tamil
  return (
    <footer className="ftr">
      <div className="wrap">
        <div className="ftr-cols">
          <div className="ftr-col">
            <h3>
              {t("v9.ftr.1")}
            </h3>
            <ul>
              <li>
                <a href={`${home}#how`}>
                  {t("v9.ftr.2")}
                </a>
              </li>
              {landingSamples().length > 0 ? (
                <li>
                  <a href={`${home}#sample-calls`}>
                    {t("v9.ftr.3")}
                  </a>
                </li>
              ) : null}
              <li>
                <a href={`${home}#finder`}>
                  {t("v9.ftr.4")}
                </a>
              </li>
              <li>
                <a href={pages?.pricing ?? `${home}#pricing`}>
                  {t("v9.ftr.5")}
                </a>
              </li>
            </ul>
          </div>
          {industryPages() ? (
            <div className="ftr-col">
              <h3>
                {t("v9.ftr.6")}
              </h3>
              <ul>
                {picks.footer.map(({ label, slug }) => (
                  <li key={slug}>
                    <Link href={industryPath(trade, slug)}>{t(label as Parameters<SiteT>[0])}</Link>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          <div className="ftr-col">
            <h3>
              {t("v9.ftr.12")}
            </h3>
            <ul>
              {FOOT_LANGS.map(([to, key]) => (
                <li key={to}>
                  <FootLang to={to} href={sitePath(to, { kind: "home" })} label={t(key)} />
                </li>
              ))}
            </ul>
          </div>
          <div className="ftr-col">
            <h3>
              {t("v9.ftr.17")}
            </h3>
            <ul>
              <li>
                <a href={`${home}#calc`}>
                  {t("v9.ftr.18")}
                </a>
              </li>
              <li>
                <a href={`${home}#faq`}>
                  {t("v9.ftr.19")}
                </a>
              </li>
              <li>
                <a href={`${home}#try-it`}>
                  {t("v9.ftr.20")}
                </a>
              </li>
              <li>
                <Link href={sitePath(lang, { kind: "page", page: "help" })} prefetch={false}>
                  {t("nav.help")}
                </Link>
              </li>
              <li>
                <Link href={sitePath(lang, { kind: "page", page: "status" })} prefetch={false}>
                  {t("nav.status")}
                </Link>
              </li>
              {developerDocs() ? (
                <li>
                  <Link href={devDocsPath(trade)} prefetch={false} data-part="footer-dev-docs">
                    {devDocsIn(trade).label}
                  </Link>
                </li>
              ) : null}
            </ul>
          </div>
          <div className="ftr-col">
            <h3>
              {t("v9.ftr.21")}
            </h3>
            <ul>
              <li>
                <a href={pages?.contact ?? `${home}#contact`}>
                  {t("v9.ftr.22")}
                </a>
              </li>
              <li>
                <Link href="/privacy" prefetch={false}>
                  {t("v9.ftr.23")}
                </Link>
              </li>
              <li>
                <Link href="/terms" prefetch={false}>
                  {t("v9.ftr.24")}
                </Link>
              </li>
              <li>
                <Link href="/data-deletion" prefetch={false}>
                  {t("v9.ftr.25")}
                </Link>
              </li>
              <li>
                <Link href={sitePath(lang, { kind: "page", page: "acceptable-use" })} prefetch={false}>
                  {t("nav.aup")}
                </Link>
              </li>
              <li>
                <Link href={sitePath(lang, { kind: "page", page: "refunds" })} prefetch={false}>
                  {t("nav.refunds")}
                </Link>
              </li>
              <li>
                <Link href={sitePath(lang, { kind: "page", page: "talk-to-us" })} prefetch={false}>
                  {t("nav.talk")}
                </Link>
              </li>
              <li>
                <a href={loginHref()}>
                  {t("h2.nav.login")}
                </a>
              </li>
              {pages?.more?.map((m) => (
                <li key={m.href}>
                  <Link href={m.href} prefetch={false}>
                    {m.label}
                  </Link>
                </li>
              ))}
              <li>
                <CookieSettingsLink label={legal("legal.cookies.link")} />
              </li>
            </ul>
          </div>
        </div>
        <div className="ftr-meta">
          {/* the support line (M4, M5, 16 Dec 2026): the support address, and the hours and the GSTIN once they are known (lib/site/business.ts: a fact that is null is not drawn) */}
          <p className="ftr-facts" data-part="footer-facts">
            {t("facts.title")}: <a href={`mailto:${BUSINESS_FACTS.supportEmail}`}>{BUSINESS_FACTS.supportEmail}</a>
            {BUSINESS_FACTS.supportHours ? ` · ${t(BUSINESS_FACTS.supportHours)}` : null}
            {BUSINESS_FACTS.gstin ? ` · ${t("facts.gstin")} ${BUSINESS_FACTS.gstin}` : null}
          </p>
          <div className="ftr-langs">
            <FootLang to="en" href={hrefs?.en ?? sitePath("en", { kind: "home" })} label={t("v9.ftr.16")} current={lang === "en"} />
            <FootLang to="te" href={hrefs?.te ?? sitePath("te", { kind: "home" })} label={t("v9.ftr.26")} current={lang === "te"} />
            <FootLang to="hi" href={hrefs?.hi ?? sitePath("hi", { kind: "home" })} label={t("v9.ftr.27")} current={lang === "hi"} />
            <FootLang to="kn" href={hrefs?.kn ?? sitePath("kn", { kind: "home" })} label={t("v9.ftr.28")} current={lang === "kn"} />
            {hrefs?.ta ? <FootLang to="ta" href={hrefs.ta} label={SITE_LANGUAGE_NAMES.ta.native} current={lang === "ta"} /> : null}
          </div>
        </div>
      </div>
      <div className="wm-box" aria-hidden="true">
        <div className="wm">
          <span className="wm-bar wm-b1"></span>
          <span className="wm-bar wm-b2"></span>
          <span className="wm-bar wm-b3"></span>
          <span className="wm-t" data-name={BRAND_NAME}></span>
        </div>
      </div>
    </footer>
  );
}

