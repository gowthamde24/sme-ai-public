import { ArrowDown, ArrowUp, ArrowUpDown, AudioLines, Languages, Mic, Phone as PhoneIcon } from "lucide-react";
import Link from "next/link";

import type { SiteLang } from "@/i18n/lang";
import type { SiteT } from "@/i18n/site";
import { DEV_GUIDE_SLUG, industryPath } from "@/lib/site/industries";
import { industryIn } from "@/lib/site/industry-words";
import picks from "@/lib/site/landing-picks.json";
import { LANDING_LANG_NAMES, type LandingLang } from "@/lib/site/landing-samples-types";
import counts from "@/lib/site/sample-voice-counts.json";

import { MarkCrm, MarkForms, MarkMeta, MarkSheets, MarkToday, MarkUpload, MarkWhatsApp } from "./brands";
import { OrbRingLazy } from "./lazy";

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

type Way = "in" | "out" | "both";
type Tool = { key: string; name: string; way: Way; note?: string; soon?: boolean; mark: React.ReactNode };
/** The hub's drawing, in its own units (design/v9.css places the names on the same ones): four names at each side, the orb in the middle. */
const HUB = { w: 1000, h: 460, cx: 500, cy: 230, r: 92, left: 300, right: 700, rows: [58, 173, 287, 402] } as const;
const WAY_ICON = { in: ArrowUp, out: ArrowDown, both: ArrowUpDown } as const;

/** Where a tool's line starts (beside its name) and ends (at the orb's edge). */
function line(i: number): { from: string; to: string } {
  const x = i < 4 ? HUB.left : HUB.right;
  const y = HUB.rows[i % 4];
  const far = Math.hypot(HUB.cx - x, HUB.cy - y);
  const at = (a: number, c: number) => (c - ((c - a) / far) * HUB.r).toFixed(1);
  return { from: `${x} ${y}`, to: `${at(x, HUB.cx)} ${at(y, HUB.cy)}` };
}

/**
 * "Works with what you already use" (owner, 11 Dec 2026, second round): one hub with the voice orb in the middle and each tool named once. The arrows say which way things go, checked in the code: Google Sheets
 * (a linked sheet brings leads in, results are written into one), Zoho and HubSpot (new leads are read, results are written) and WhatsApp (set up with you) go both ways; the website form and uploaded lists only
 * come in; Facebook leads are not open yet (dashed, nothing moves); the Today screen only receives. The small dots are SVG motion along the lines, hidden for reduced motion. On a phone: the orb, then the names, each with its arrow.
 */
export function V9Works({ t }: { t: SiteT }) {
  const tools: Tool[] = [
    { key: "form", name: t("v9.how.4"), way: "in", mark: <MarkForms /> },
    { key: "uploads", name: t("v9.how.6"), way: "in", mark: <MarkUpload /> },
    { key: "facebook", name: t("v9.v2.works.fb"), way: "in", note: t("v9.v2.works.soon"), soon: true, mark: <MarkMeta /> },
    { key: "whatsapp", name: "WhatsApp", way: "both", note: t("v9.v2.works.setup"), mark: <MarkWhatsApp /> },
    { key: "today", name: t("v9.how.11"), way: "out", mark: <MarkToday /> },
    { key: "sheets", name: "Google Sheets", way: "both", mark: <MarkSheets /> },
    { key: "zoho", name: "Zoho", way: "both", mark: <MarkCrm /> },
    { key: "hubspot", name: "HubSpot", way: "both", mark: <MarkCrm /> },
  ];
  const said = { in: t("v9.hub.in"), out: t("v9.hub.out"), both: t("v9.hub.both") };
  return (
    <section className="sec sec-white v2-works" id="works" aria-labelledby="v2-works-h">
      <div className="wrap">
        <header className="sec-head">
          <h2 id="v2-works-h" className="sec-h2">{t("v9.v2.works.h")}</h2>
        </header>
        <div className="hub9" data-part="hub">
          <svg className="hub9-lines" viewBox={`0 0 ${HUB.w} ${HUB.h}`} aria-hidden="true">
            <defs>
              <marker id="hub9-head" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M0 0 10 5 0 10z" fill="#c2410c" />
              </marker>
            </defs>
            {tools.map((x, i) => {
              const { from, to } = line(i);
              return (
                <path key={x.key} data-line={x.key} data-way={x.way} className={x.soon ? "is-soon" : undefined} d={`M${from}L${to}`} markerEnd={x.way === "out" ? undefined : "url(#hub9-head)"} markerStart={x.way === "in" ? undefined : "url(#hub9-head)"} />
              );
            })}
            {/* a dot for each way a line really goes; none on a line that is not open yet. Each starts part-way along (a negative begin), so none ever waits at the drawing's corner */}
            {tools.flatMap((x, i) => {
              if (x.soon) return [];
              const { from, to } = line(i);
              const runs = [...(x.way === "out" ? [] : [{ way: "in", path: `M${from}L${to}` }]), ...(x.way === "in" ? [] : [{ way: "out", path: `M${to}L${from}` }])];
              return runs.map((run, n) => (
                <circle key={`${x.key}-${run.way}`} className="hub9-dot" data-dot={x.key} data-dot-way={run.way} r="4.5">
                  <animateMotion dur="2.8s" repeatCount="indefinite" begin={`-${(i * 0.45 + n * 1.4).toFixed(2)}s`} path={run.path} />
                </circle>
              ));
            })}
          </svg>
          <div className="hub9-orb" aria-hidden="true">
            <OrbRingLazy state="ambient" size="xl" />
          </div>
          <ul className="hub9-list">
            {tools.map((x) => {
              const Icon = WAY_ICON[x.way];
              return (
                <li key={x.key} data-tool={x.key} data-way={x.way} className={x.soon ? "is-soon" : undefined}>
                  {x.mark}
                  <span className="hub9-name">
                    {x.name}
                    {x.note ? <small> {x.note}</small> : null}
                  </span>
                  <span className="sr-only">{said[x.way]}</span>
                  <Icon className="hub9-way" aria-hidden="true" />
                </li>
              );
            })}
          </ul>
        </div>
        <p className="sec-sub v2-works-foot" data-tool="zaps">{t("v9.v2.works.dev")}</p>
        <p className="sec-sub v2-works-foot">{t("v9.v2.works.foot")}</p>
      </div>
    </section>
  );
}

const STEP_ICONS = [AudioLines, Mic, Languages, PhoneIcon] as const;
/** The k-th of `used` lit dots among `tried`, spread over the grid. */
const litAt = (tried: number, used: number): Map<number, number> => new Map(Array.from({ length: used }, (_, k) => [Math.floor(((k + 0.5) * tried) / used), k]));

/**
 * How the sample calls' voices were chosen, shown and not written (owner, 11 Dec 2026, second round): four steps in one row, then a grid of dots for each language, one per voice tried, lit for the voices in the
 * approved calls (lib/site/sample-voice-counts.json, which says where each number was counted). The light-up is CSS, run by the page's own scroll reveal. Drawn only under the sample calls themselves.
 */
export function V9Chose({ t }: { t: SiteT }) {
  // the three counted figures: test recordings (a floor), voices tried per Indian language, languages
  const figures = [`${counts.recordings.toLocaleString("en-IN")}+`, String(counts.headline), String(counts.languages.length)];
  return (
    <section className="sec sec-soft v2-chose" aria-labelledby="v2-chose-h" data-reveal="">
      <div className="wrap">
        <header className="sec-head">
          <p className="sec-eye">{t("v9.chose.eye")}</p>
          <h2 id="v2-chose-h" className="sec-h2">{t("v9.chose.h")}</h2>
        </header>
        <ol className="steps9">
          {([1, 2, 3, 4] as const).map((n) => {
            const Icon = STEP_ICONS[n - 1];
            return (
              <li key={n}>
                <span className="steps9-icon">
                  <Icon width="22" height="22" aria-hidden="true" />
                </span>
                <b>{n === 4 ? t("v9.chose.4.big") : figures[n - 1]}</b>
                <span>{t(`v9.chose.${n}.t`)}</span>
              </li>
            );
          })}
        </ol>
        <ul className="dots9">
          {counts.languages.map((l) => {
            const lit = litAt(l.tried, l.used);
            const words = t("v9.chose.of", { used: l.used, tried: l.tried });
            return (
              <li key={l.code} data-lang={l.code}>
                <h3 lang={l.code}>{LANDING_LANG_NAMES[l.code as LandingLang]}</h3>
                <div className="dots9-grid" aria-hidden="true">
                  {Array.from({ length: l.tried }, (_, i) => (
                    <i key={i} className={lit.has(i) ? `on d${lit.get(i)}` : undefined} />
                  ))}
                </div>
                <p>{words}</p>
              </li>
            );
          })}
        </ul>
        <p className="vnote">{t("v9.chose.legend")}</p>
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
