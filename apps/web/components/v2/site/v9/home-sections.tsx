import { ClipboardCheck, Clock, Ear, Hand, MessagesSquare, PhoneOff, ShieldCheck } from "lucide-react";
import Link from "next/link";

import type { SiteLang } from "@/i18n/lang";
import type { SiteKey, SiteT } from "@/i18n/site";
import { ADDRESSES } from "@/lib/site/business";
import { DEV_GUIDE_SLUG, industryPath } from "@/lib/site/industries";
import biz from "@/lib/site/biz-panels.json";
import counts from "@/lib/site/sample-voice-counts.json";
import fillers from "@/lib/site/fillers.json";
import captions from "@/lib/site/hero-captions.json";
import { LANDING_LANG_NAMES, LANDING_LANGS, type LandingLang, type LandingSample } from "@/lib/site/landing-samples-types";
import { sitePath } from "@/lib/site/paths";

import { MarkCrm, MarkForms, MarkMeta, MarkSheets, MarkToday, MarkUpload, MarkWhatsApp } from "./brands";
import type { CallLang } from "./call-card";
import { BizPickerLazy, CallCardLazy, OrbRingLazy } from "./lazy";

/**
 * The home page's sections that the redesign of 11 Dec 2026 drew anew (planner's brief: phone first, pictures and live examples carry the meaning, one button label everywhere). Server markup; the two islands
 * (the call card and the business picker) are chunks of their own. Nothing here says more than the product does today: what is not released says "set up with you" or "coming soon".
 */
const k = (s: string) => s as SiteKey;
/** The languages the examples and calls exist in: a Tamil visitor gets the English ones. */
const spoken = (lang: SiteLang): LandingLang => LANDING_LANGS.find((l) => l === lang) ?? "en";

// ------------------------------------------------------------------------------------------------ the first screen

export function V9Hero({ t, lang, samples }: { t: SiteT; lang: SiteLang; samples: readonly LandingSample[] }) {
  const langs: CallLang[] = LANDING_LANGS.map((code) => {
    const sample = samples.find((s) => s.language === code && s.kind === captions.kind);
    const call = captions.calls[code];
    // the words follow the sound only while the sound is the one they were timed on
    const timed = !sample || Math.abs(sample.seconds - call.seconds) < 0.5;
    return { code, name: LANDING_LANG_NAMES[code], id: sample?.id ?? null, seconds: sample?.seconds ?? call.seconds, lines: timed ? (call.lines as CallLang["lines"]) : [] };
  });
  return (
    <section className="hero9" id="hero">
      <div className="wrap hero9-in">
        <div className="hero9-words">
          <h1>
            {t("v9.hero.3")
              .split(/(?<=[.।])\s+/)
              .map((sentence) => (
                <span key={sentence}>{sentence} </span>
              ))}
          </h1>
          <p className="hero9-sub">{t("v9.hero.4")}</p>
          <a href="#early-access" className="btn-primary hero9-cta" data-part="hero-cta">
            {t("v9.hero.5")}
          </a>
          <p className="hero9-note">{t("v9.hero.6")}</p>
        </div>
        <div className="hero9-call">
          <CallCardLazy
            langs={langs}
            first={spoken(lang)}
            words={{ title: t("v9.call.title"), shop: t("v9.call.shop"), play: t("v9.call.play"), pause: t("v9.call.pause"), summary: t("v9.call.summary"), assistant: t("v9.call.assistant"), caller: t("v9.call.caller"), langAria: t("v9.smp.lang.aria"), fail: t("v9.lsp.fail"), silent: t("v9.lsp.silent") }}
          />
          <p className="hero9-proof">{t("v9.v2.proof.1")}</p>
        </div>
      </div>
    </section>
  );
}

// ------------------------------------------------------------------------------------------------ what does your business do

export function V9Biz({ t, lang, samples }: { t: SiteT; lang: SiteLang; samples: readonly LandingSample[] }) {
  const line = spoken(lang);
  const tiles = biz.tiles.map((x) => ({
    key: x.key,
    label: t(k(`v9.biz.${x.key}`)),
    icon: x.icon,
    type: x.type,
    id: samples.find((s) => s.language === line && s.kind === x.kind)?.id ?? null,
    things: x.things.map((thing) => ({ key: thing, text: t(k(`v9.thing.${thing}`)) })),
    lines: x.lines[line] as { who: "a" | "c"; text: string }[],
  }));
  return (
    <section className="sec sec-white" id="pick" aria-labelledby="v9-pick-h">
      <div className="wrap">
        <header className="sec-head">
          <h2 id="v9-pick-h" className="sec-h2">{t("v9.v2.pick.h")}</h2>
        </header>
        <BizPickerLazy tiles={tiles} lineLang={line} words={{ group: t("v9.v2.pick.h"), hear: t("v9.biz.hear"), stop: t("v9.biz.stop"), fail: t("v9.lsp.fail"), sample: t("v9.biz.sample"), assistant: t("v9.call.assistant"), caller: t("v9.call.caller") }} />
      </div>
    </section>
  );
}

// ------------------------------------------------------------------------------------------------ made to sound natural

const BEHAVIOURS = [Ear, Hand, Clock, PhoneOff] as const;
export function V9Natural({ t }: { t: SiteT }) {
  const figures = [
    { n: `${counts.recordings.toLocaleString("en-IN")}+`, words: t("v9.nat.rec") },
    { n: `${counts.headline}+`, words: t("v9.nat.voices") },
    { n: String(counts.languages), words: t("v9.nat.langs") },
  ];
  return (
    <section className="sec sec-soft nat9" aria-labelledby="v9-nat-h">
      <div className="wrap">
        <header className="sec-head">
          <h2 id="v9-nat-h" className="sec-h2">{t("v9.nat.h")}</h2>
        </header>
        <ul className="nat9-figures">
          {figures.map((f) => (
            <li key={f.words}>
              <b>{f.n}</b>
              <span>{f.words}</span>
            </li>
          ))}
        </ul>
        <h3 className="nat9-sub">{t("v9.nat.fillers")}</h3>
        <ul className="nat9-chips" data-part="fillers">
          {fillers.fillers.map((f) => (
            <li key={f.words} lang={f.lang}>{f.words}</li>
          ))}
        </ul>
        <ul className="nat9-does">
          {([1, 2, 3, 4] as const).map((n) => {
            const Icon = BEHAVIOURS[n - 1];
            return (
              <li key={n}>
                <Icon width="24" height="24" aria-hidden="true" />
                <span>{t(`v9.nat.b${n}`)}</span>
                <q data-who={n === 2 ? "c" : "a"}>{t(`v9.nat.b${n}.say`)}</q>
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
}

// ------------------------------------------------------------------------------------------------ what connects

type Node = { key: string; name: string; note?: string; mark: React.ReactNode };
/** The drawing's own units: design/v9.css places the round marks on the same ones. */
const WIDE = { w: 1000, h: 440, cx: 500, cy: 220, orb: 66, inX: 262, outX: 738, inY: [55, 165, 275, 385], outY: [44, 132, 220, 308, 396] } as const;
const TALL = { w: 360, h: 530, cx: 180, cy: 268, orb: 54, inY: 108, outY: 410, inX: [45, 135, 225, 315], outX: [36, 108, 180, 252, 324] } as const;
const wideIn = (i: number) => `M${WIDE.inX + 26} ${WIDE.inY[i]}C${WIDE.inX + 112} ${WIDE.inY[i]} ${WIDE.cx - 170} ${WIDE.cy} ${WIDE.cx - WIDE.orb} ${WIDE.cy}`;
const wideOut = (i: number) => `M${WIDE.cx + WIDE.orb} ${WIDE.cy}C${WIDE.cx + 170} ${WIDE.cy} ${WIDE.outX - 112} ${WIDE.outY[i]} ${WIDE.outX - 26} ${WIDE.outY[i]}`;
const tallIn = (i: number) => `M${TALL.inX[i]} ${TALL.inY + 25}C${TALL.inX[i]} ${TALL.inY + 80} ${TALL.cx} ${TALL.inY + 60} ${TALL.cx} ${TALL.cy - TALL.orb}`;
const tallOut = (i: number) => `M${TALL.cx} ${TALL.cy + TALL.orb}C${TALL.cx} ${TALL.outY - 52} ${TALL.outX[i]} ${TALL.outY - 62} ${TALL.outX[i]} ${TALL.outY - 26}`;

/** One soft light that travels a source's curve into the middle and then a result's curve out of it: the way things really go. Hidden for reduced motion (design/v9.css). */
const Light = ({ path, r }: { path: string; r: number }) => (
  <circle className="flow9-light" r={r} fill="url(#flow9-glow)">
    <animateMotion dur="5s" begin="-1s" repeatCount="indefinite" path={path} />
  </circle>
);

/**
 * "Works with what you already use" (owner, 11 Dec 2026): thin curves from round marks into the voice orb and out again; no arrowheads, no dots; one soft light. Left to right on a desktop, top to bottom on a phone.
 * Website forms, Facebook and Instagram lead forms (set up with you: they come through Zapier or Make today), uploaded lists and Google Sheets go in; the Today screen, WhatsApp (set up with you), Google Sheets, Zoho
 * and HubSpot come out.
 */
export function V9Works({ t, lang }: { t: SiteT; lang: SiteLang }) {
  const sources: Node[] = [
    { key: "form", name: t("v9.how.4"), mark: <MarkForms /> },
    { key: "meta", name: t("v9.hub.meta"), note: t("v9.v2.works.setup"), mark: <MarkMeta /> },
    { key: "uploads", name: t("v9.how.6"), mark: <MarkUpload /> },
    { key: "sheets-in", name: "Google Sheets", mark: <MarkSheets /> },
  ];
  const results: Node[] = [
    { key: "today", name: t("v9.how.11"), mark: <MarkToday /> },
    { key: "whatsapp", name: "WhatsApp", note: t("v9.v2.works.setup"), mark: <MarkWhatsApp /> },
    { key: "sheets-out", name: "Google Sheets", mark: <MarkSheets /> },
    { key: "zoho", name: "Zoho", mark: <MarkCrm /> },
    { key: "hubspot", name: "HubSpot", mark: <MarkCrm /> },
  ];
  const side = (side: "in" | "out", head: string, nodes: Node[]) => (
    <div data-side={side}>
      <h3 className="sr-only">{head}</h3>
      <ul>
        {nodes.map((x) => (
          <li key={x.key} data-tool={x.key}>
            <span className="flow9-mark">{x.mark}</span>
            <span className="flow9-name">
              {x.name}
              {x.note ? <small> {x.note}</small> : null}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
  return (
    <section className="sec sec-white" id="works" aria-labelledby="v9-works-h">
      <div className="wrap">
        <header className="sec-head">
          <h2 id="v9-works-h" className="sec-h2">{t("v9.v2.works.h")}</h2>
        </header>
        <div className="flow9" data-part="flow">
          {(["wide", "tall"] as const).map((shape) => {
            const wide = shape === "wide";
            const box = wide ? WIDE : TALL;
            return (
              <svg key={shape} className={`flow9-lines is-${shape}`} viewBox={`0 0 ${box.w} ${box.h}`} aria-hidden="true">
                {sources.map((x, i) => <path key={x.key} d={wide ? wideIn(i) : tallIn(i)} />)}
                {results.map((x, i) => <path key={x.key} d={wide ? wideOut(i) : tallOut(i)} />)}
                {/* Google Sheets in, the Today screen out */}
                <Light path={wide ? `${wideIn(3)}${wideOut(0)}` : `${tallIn(3)}${tallOut(0)}`} r={wide ? 12 : 9} />
              </svg>
            );
          })}
          <svg width="0" height="0" aria-hidden="true" focusable="false">
            <defs>
              <radialGradient id="flow9-glow">
                <stop offset="0" stopColor="#ea580c" stopOpacity="0.95" />
                <stop offset="0.45" stopColor="#ea580c" stopOpacity="0.5" />
                <stop offset="1" stopColor="#ea580c" stopOpacity="0" />
              </radialGradient>
            </defs>
          </svg>
          <div className="flow9-orb" aria-hidden="true">
            <OrbRingLazy state="ambient" size="xl" />
          </div>
          {side("in", t("v9.how.3"), sources)}
          {side("out", t("v9.how.10"), results)}
        </div>
        <p className="flow9-foot">
          {t("v9.v2.works.dev")} <Link href={industryPath(lang === "ta" ? "en" : lang, DEV_GUIDE_SLUG)} data-part="dev-guide-link">{t("v9.v2.dev.go")}</Link>
        </p>
      </div>
    </section>
  );
}

// ------------------------------------------------------------------------------------------------ late call-backs

/** One enquiry, two timelines: without a fast call-back the line runs on to nothing; with it, two minutes later there is a visit. */
export function V9Late({ t }: { t: SiteT }) {
  return (
    <section className="sec sec-soft" id="calc" aria-labelledby="v9-late-h">
      <div className="wrap">
        <header className="sec-head">
          <h2 id="v9-late-h" className="sec-h2">{t("v9.calc.2")}</h2>
        </header>
        <div className="late9" data-part="late-callback">
          <p className="late9-start">
            <b>{t("v9.cmp.time")}</b> {t("v9.cmp.enq")}
          </p>
          <div className="late9-row is-without">
            <p className="late9-label">{t("v9.cmp.without")}</p>
            <span className="late9-track" aria-hidden="true">
              <i />
              <i />
            </span>
            <p className="late9-end">{t("v9.cmp.without.t")}</p>
          </div>
          <div className="late9-row is-with">
            <p className="late9-label">{t("v9.cmp.with")}</p>
            <span className="late9-track" aria-hidden="true">
              <i />
              <i />
            </span>
            <p className="late9-end">{t("v9.cmp.with.t")}</p>
          </div>
        </div>
        <p className="vnote">{t("v9.calc.4")}</p>
      </div>
    </section>
  );
}

// ------------------------------------------------------------------------------------------------ the icon strip

const STRIP = [MessagesSquare, ClipboardCheck, ShieldCheck] as const;
export function V9Strip({ t }: { t: SiteT }) {
  return (
    <section className="sec-strip" aria-label={t("v9.v2.why.h")}>
      <ul className="wrap strip9">
        {([1, 2, 3] as const).map((n) => {
          const Icon = STRIP[n - 1];
          return (
            <li key={n}>
              <Icon width="26" height="26" aria-hidden="true" />
              <span>{t(`v9.strip.${n}`)}</span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

// ------------------------------------------------------------------------------------------------ the last call to action

/** The foot of the page: one line, one button, the e-mail. The button opens the form's sheet; without script (or while the waitlist is off) it goes to the contact page, which has the same form. */
export function V9Band({ t, lang }: { t: SiteT; lang: SiteLang }) {
  return (
    <section className="sec sec-white" id="early-access">
      <div className="wrap">
        <div className="band9" id="contact">
          <h2>{t("v9.cta.1")}</h2>
          <a href={sitePath(lang, { kind: "page", page: "contact" })} data-early="" className="btn-primary">
            {t("v9.cta.3")}
          </a>
          <p className="band9-note">{t("v9.hero.6")}</p>
          <p className="band9-mail">
            {t("v9.cta.4")} <a href={`mailto:${ADDRESSES.hello}`}>{ADDRESSES.hello}</a>
          </p>
        </div>
      </div>
    </section>
  );
}
