import { ClipboardCheck, MessagesSquare, ShieldCheck } from "lucide-react";
import Link from "next/link";

import type { SiteLang } from "@/i18n/lang";
import type { SiteKey, SiteT } from "@/i18n/site";
import { ADDRESSES } from "@/lib/site/business";
import { DEV_GUIDE_SLUG, industryPath } from "@/lib/site/industries";
import biz from "@/lib/site/biz-panels.json";
import counts from "@/lib/site/sample-voice-counts.json";
import strip from "@/lib/site/connector-strip.json";
import fillers from "@/lib/site/fillers.json";
import { sitePath } from "@/lib/site/paths";

import { MarkCrm, MarkForms, MarkMeta, MarkSheets, MarkToday, MarkUpload, MarkWhatsApp } from "./brands";
import { BizPickerLazy, HeroOrbLazy, OrbRingLazy } from "./lazy";

/**
 * The home page's sections that the redesign of 11 Dec 2026 drew anew (planner's brief: phone first, pictures and live examples carry the meaning, one button label everywhere). Server markup; the two islands
 * (the call card and the business picker) are chunks of their own. Nothing here says more than the product does today: what is not released says "set up with you" or "coming soon".
 */
const k = (s: string) => s as SiteKey;

// ------------------------------------------------------------------------------------------------ the first screen

/** The four greetings under the orb, each in its own script: the languages it speaks, shown rather than listed. */
const GREETINGS = [["te", "నమస్కారం"], ["hi", "नमस्ते"], ["kn", "ನಮಸ್ಕಾರ"], ["en", "Hello"]] as const;

/**
 * The first screen (owner, 11 Dec 2026: "Every call answered, every lead followed up, in big: that is enough"): the headline set large, one sentence, the one button, and the product's own voice orb as the one
 * moving thing. No sample call here: the calls are in one place, further down. The words rise in once on load; under reduced motion everything is simply there.
 */
/** `start`: after LAUNCH, the sign-up address (every "join" button goes there); before, the early-access section. */
export function V9Hero({ t, start = "#early-access" }: { t: SiteT; lang: SiteLang; start?: string }) {
  const lines = t("v9.hero.3").split(/(?<=[.।])\s+/);
  return (
    <section className="hero9" id="hero">
      <div className="wrap hero9-in">
        <div className="hero9-words">
          <h1>
            {lines.map((sentence, i) => (
              <span key={sentence} className="hero9-line" data-i={i}>
                {/* the last word keeps its full stop, so the stop never drops to a line of its own (Kannada, 11 Dec 2026) */}
                {sentence.slice(0, sentence.lastIndexOf(" ") + 1)}
                <span className="hero9-last">{sentence.slice(sentence.lastIndexOf(" ") + 1)}</span>{" "}
              </span>
            ))}
          </h1>
          <p className="hero9-sub">{t("v9.hero.4")}</p>
          <div className="hero9-act">
            <a href={start} className="btn-primary hero9-cta" data-part="hero-cta">
              {t("v9.hero.5")}
            </a>
            <p className="hero9-note">{t("v9.price.free")}</p>
          </div>
        </div>
        <div className="hero9-orb" aria-hidden="true">
          <span className="orb9">
            <HeroOrbLazy />
          </span>
          <ul className="hero9-hello">
            {GREETINGS.map(([code, word]) => (
              <li key={code} lang={code}>{word}</li>
            ))}
          </ul>
        </div>
      </div>
      <p className="wrap hero9-proof">{t("v9.v2.proof.1")}</p>
    </section>
  );
}

// ------------------------------------------------------------------------------------------------ what does your business do

export function V9Biz({ t, hear }: { t: SiteT; lang: SiteLang; /** the link to the sample calls, only when the page has them */ hear: boolean }) {
  const tiles = biz.tiles.map((x) => ({
    key: x.key,
    label: t(k(`v9.biz.${x.key}`)),
    icon: x.icon,
    type: x.type,
    things: x.things.map((thing) => ({ key: thing, text: t(k(`v9.thing.${thing}`)) })),
    outcome: { title: t(k(`v9.out.${x.key}.t`)), detail: t(k(`v9.out.${x.key}.d`)) },
  }));
  return (
    <section className="sec sec-white" id="pick" aria-labelledby="v9-pick-h">
      <div className="wrap">
        <header className="sec-head">
          <h2 id="v9-pick-h" className="sec-h2">{t("v9.v2.pick.h")}</h2>
        </header>
        <BizPickerLazy tiles={tiles} words={{ group: t("v9.v2.pick.h"), today: t("v9.out.h"), fresh: t("v9.out.new"), hear: hear ? t("v9.biz.hear") : null }} />
      </div>
    </section>
  );
}

// ------------------------------------------------------------------------------------------------ made to sound natural

/**
 * Made to sound natural (owner, 11 Dec 2026: "the information is good, the way of showing it is not"): the three counted figures set large; the small words people use, set as type in their own scripts (each word
 * stands in a line of an approved sample call: lib/site/fillers.json); and one call with the four moments the phone line handles (app/telephony: the apology, the barge-in, the silence check, the closing line),
 * each what happened, then what the assistant said.
 */
export function V9Natural({ t }: { t: SiteT }) {
  const figures = [
    { n: `${counts.recordings.toLocaleString("en-IN")}+`, words: t("v9.nat.rec") },
    { n: `${counts.headline}+`, words: t("v9.nat.voices") },
    { n: String(counts.languages), words: t("v9.nat.langs") },
  ];
  const moments = [
    { n: 1, event: t("v9.nat.c1"), say: t("v9.nat.b1.say"), who: "a" },
    { n: 2, event: t("v9.nat.c2"), say: t("v9.nat.b2.say"), who: "c", cut: t("v9.nat.cut"), after: t("v9.nat.stops") },
    { n: 3, event: t("v9.nat.c3"), say: t("v9.nat.b3.say"), who: "a" },
    { n: 4, event: t("v9.nat.c4"), say: t("v9.nat.b4.say"), who: "a" },
  ] as const;
  return (
    <section className="sec sec-soft nat9" aria-labelledby="v9-nat-h">
      <div className="wrap">
        <header className="sec-head">
          <h2 id="v9-nat-h" className="sec-h2">{t("v9.nat.h")}</h2>
        </header>
        <div className="nat9-grid">
          <ul className="nat9-figures">
            {figures.map((f) => (
              <li key={f.words}>
                <b>{f.n}</b>
                <span>{f.words}</span>
              </li>
            ))}
          </ul>
          <ol className="nat9-call" data-part="call-moments">
            {moments.map((m) => (
              <li key={m.n}>
                <p className="nat9-tag">{t(`v9.nat.b${m.n}`)}</p>
                <p className="nat9-event">{m.event}</p>
                {"cut" in m ? <p className="nat9-bubble is-cut" data-who="a">{m.cut}</p> : null}
                <p className="nat9-bubble" data-who={m.who}>{m.say}</p>
                {"after" in m ? <p className="nat9-event">{m.after}</p> : null}
              </li>
            ))}
          </ol>
        </div>
        <div className="nat9-words" data-part="fillers">
          <h3>{t("v9.nat.fillers")}</h3>
          <ul>
            {fillers.fillers.map((f) => (
              <li key={f.words} lang={f.lang}>{f.words}</li>
            ))}
          </ul>
        </div>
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

/**
 * One soft light that travels a source's curve into the middle and then a result's curve out of it: the way things really go. Three trips, then it fades (12 Dec 2026: a light that never stopped repainted the
 * whole page sixty times a second on a phone); the SVG clock is paused while the section is off screen (anim-gate.tsx), so the trips happen when someone is looking. Hidden for reduced motion (design/v9.css).
 */
const Light = ({ path, r }: { path: string; r: number }) => (
  <circle className="flow9-light" r={r} fill="url(#flow9-glow)">
    <animateMotion dur="5s" begin="0s" repeatCount="3" fill="freeze" path={path} />
    <animate attributeName="opacity" from="1" to="0" begin="14.4s" dur="0.6s" fill="freeze" />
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
    { key: "meta", name: t("v9.hub.meta"), mark: <MarkMeta /> }, // "Facebook leads (soon)": not "set up with you" until Meta approves (owner, 22 Dec 2026)
    { key: "uploads", name: t("v9.how.6"), mark: <MarkUpload /> },
    { key: "sheets-in", name: "Google Sheets", mark: <MarkSheets /> },
  ];
  const results: Node[] = [
    { key: "today", name: t("v9.how.11"), mark: <MarkToday /> },
    { key: "whatsapp", name: "WhatsApp", mark: <MarkWhatsApp />, note: t("v9.conn.setup.short") },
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
        <div className="conn9" data-part="connector-strip">
          <p className="conn9-line">{t("v9.conn.line")}</p>
          {strip.rows.map((row, r) => {
            const names = [...row.names.map((x) => (typeof x === "string" ? x : t(k(x.key)))), ...("more" in row && row.more ? [t("v9.conn.more")] : [])];
            return (
              <div key={r}>
              {/* honest labels (14 Dec 2026): only what is proven on real accounts is "Works with"; the rest is "Set up with you" */}
              <p className="conn9-row-h" data-row={r === 0 ? "works" : "setup"}>{t(k(row.label))}</p>
              <div className="conn9-row" data-dir={r % 2 ? "right" : "left"}>
                {/* the second copy only makes the loop seamless: hidden from screen readers */}
                {[0, 1].map((copy) => (
                  <ul key={copy} aria-hidden={copy === 1 || undefined}>
                    {names.map((name, i) => (
                      <li key={name} data-more={("more" in row && row.more && i === names.length - 1) || undefined}>{name}</li>
                    ))}
                  </ul>
                ))}
              </div>
              </div>
            );
          })}
          <p className="conn9-note">{t("v9.conn.note")}</p>
        </div>
        <p className="flow9-foot">
          {t("v9.v2.works.dev")} <Link href={industryPath(lang === "ta" ? "en" : lang, DEV_GUIDE_SLUG)} data-part="dev-guide-link">{t("v9.v2.dev.go")}</Link>
        </p>
      </div>
    </section>
  );
}

// ------------------------------------------------------------------------------------------------ late call-backs

/** One enquiry, told twice, side by side: the same first moment; then the customer gone, or a visit two minutes later. The "with" side carries the accent; the line between the moments says how it went. */
export function V9Late({ t }: { t: SiteT }) {
  const stories = [
    { key: "without", label: t("v9.cmp.without"), end: t("v9.cmp.without.t") },
    { key: "with", label: t("v9.cmp.with"), end: t("v9.cmp.with.t") },
  ] as const;
  return (
    <section className="sec sec-soft" id="calc" aria-labelledby="v9-late-h">
      <div className="wrap">
        <header className="sec-head">
          <h2 id="v9-late-h" className="sec-h2">{t("v9.calc.2")}</h2>
        </header>
        <p className="late9-start">
          <b>{t("v9.cmp.time")}</b> {t("v9.cmp.enq")}
        </p>
        <div className="late9" data-part="late-callback">
          {stories.map((s) => (
            <div key={s.key} className={`late9-card is-${s.key}`}>
              <h3>{s.label}</h3>
              <span className="late9-path" aria-hidden="true">
                <i />
                <i />
              </span>
              <p>{s.end}</p>
            </div>
          ))}
        </div>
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
export function V9Band({ t, lang, start }: { t: SiteT; lang: SiteLang; /** after LAUNCH: the sign-up address (the button goes there, not to the waiting list) */ start?: string }) {
  return (
    <section className="sec sec-white" id="early-access">
      <div className="wrap">
        <div className="band9" id="contact">
          <h2>{t("v9.cta.1")}</h2>
          <a href={start ?? sitePath(lang, { kind: "page", page: "contact" })} {...(start ? { "data-part": "start-free" } : { "data-early": "" })} className="btn-primary">
            {t("v9.cta.3")}
          </a>
          <p className="band9-note">{t("v9.price.free")}</p>
          <p className="band9-mail">
            {t("v9.cta.4")} <a href={`mailto:${ADDRESSES.support}`}>{ADDRESSES.support}</a>
          </p>
        </div>
      </div>
    </section>
  );
}
