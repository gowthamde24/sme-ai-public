import type { SiteLang } from "@/i18n/lang";
import type { SiteKey, SiteT } from "@/i18n/site";
import { sampleCalls } from "@/lib/site/sample-calls";
import type { SampleEntry } from "@/lib/site/sample-calls-types";
import { planVars } from "@/lib/site/plans";
import { DEMO_LANGS, VOICES, WA, type DemoLang } from "@/lib/site/v9-data";

import { Phone as PhoneClient } from "./clients";
import type { TryPlan } from "./below";
import { FaqClient, HowDemoClient, JobsClient, TryItClient } from "./lazy";

/**
 * The server side of the home page's islands (landing v9): each reads its words from the string store and hands them to the client component as plain props, so no dictionary reaches the browser.
 * The sample conversations and voices are demo content (lib/site/v9-data.ts), the same in every site language.
 */
const k = (s: string) => s as SiteKey;
const words = (t: SiteT) => ({ online: t(k("v9.phone.online")), message: t(k("v9.phone.message")), today: t(k("v9.phone.today")), live: t(k("v9.phone.live")), ended: t(k("v9.phone.ended")), ai: t(k("v9.phone.ai")) });

/** The demo a page opens on: its own language; a language with no demo (Tamil) opens on Telugu. */
const demoLang = (lang: SiteLang): DemoLang => DEMO_LANGS.find((l) => l === lang) ?? "te";
const card = (t: SiteT, l: DemoLang) => ({ label: t(k(`v9.phone.label.${l}`)), asked: t(k(`v9.how.card.${l}.asked`)), lang: t(k(`v9.how.card.${l}.lang`)), next: t(k(`v9.how.card.${l}.next`)) });

/** The hero's and "While it talks" phone: the demo in the page's own language; the English page shows the Telugu call, as approved (23 Nov). */
export function Phone({ t, lang, id, still }: { t: SiteT; lang: SiteLang; id: string; still: boolean }) {
  const l = lang === "en" ? "te" : demoLang(lang);
  return <PhoneClient id={id} still={still} lang={l} demo={{ ...WA[l], label: card(t, l).label }} words={words(t)} />;
}

export function HowDemo({ t, lang }: { t: SiteT; lang: SiteLang }) {
  const w = (n: string) => t(k(`v9.how.w.${n}`));
  const cards = Object.fromEntries(DEMO_LANGS.map((l) => [l, card(t, l)])) as Record<DemoLang, ReturnType<typeof card>>;
  return <HowDemoClient first={demoLang(lang)} w={{ tabs: w("tabs"), phone: words(t), asked: w("asked"), language: w("language"), followUp: w("followup"), status: w("status"), added: w("added"), cards }} />;
}

const PLAN_KEYS = ["enquiry", "visits", "demo", "testdrive", "finder"] as const;
export function TryIt({ t }: { t: SiteT }) {
  const w = (n: string) => t(k(`v9.try.w.${n}`));
  const plans: TryPlan[] = PLAN_KEYS.map((key) => {
    const f = (n: string) => t(k(`v9.try.${key}.${n}`));
    return { key, chip: f("chip"), prompt: f("prompt"), who: f("who"), say: f("say"), when: f("when"), cost: t(k(`v9.try.${key}.cost`), planVars()) };
  });
  return <TryItClient w={{ greeting: t(k("v9.app.greeting")), ask: w("ask"), doit: t(k("v9.app.doit")), draft: w("draft"), waiting: t(k("v9.app.waiting")), who: w("who"), says: w("says"), when: w("when"), cost: t(k("v9.app.estimate")), cta: w("cta"), plans }} />;
}

const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
const LANG_NAME: Record<string, string> = { te: "తెలుగు", hi: "हिन्दी", kn: "ಕನ್ನಡ", en: "English" };
/**
 * The voices, as a still list (no tabs, no moving row, each card once; owner, 9 Dec 2026). The players are in the sample-calls section above it; a voice's card says in which languages it has a sample there
 * (the assistant voice of an approved sample call), or says plainly that it has none yet. `samples` is for tests (default: the manifest this site was built with).
 */
export function Voices({ t, lang, samples = sampleCalls() }: { t: SiteT; lang: SiteLang; samples?: readonly SampleEntry[] }) {
  const l = demoLang(lang);
  return (
    <ul className="vgrid" aria-label={t(k("v9.voices.2"))}>
      {VOICES.map((v, i) => {
        const has = DEMO_LANGS.filter((x) => samples.some((s) => s.language === x && s.voices.assistant === v.who));
        return (
          <li className="vpill" key={v.who}>
            <span className={`av${i % 2 ? " g2" : ""}`} aria-hidden="true">{v.who[0]}</span>
            <div className="txt">
              <h3>{t(k(`v9.voices.l.${slug(v.ind)}`))}</h3>
              <p className="ln" lang={l}>{v.lines[l]}</p>
              <div className="tags">
                <span className="tag">{t(k(`v9.voices.l.${slug(v.group)}`))}</span>
                <span className="who">{v.who} · {t(k(`v9.voices.l.${slug(v.dir)}`))}</span>
                {has.length > 0
                  ? <span className="soon has" data-sample="yes">{t(k("v9.voices.w.has")).replace("{languages}", has.map((x) => LANG_NAME[x]).join(" · "))}</span>
                  : <span className="soon" data-sample="none">{t(k("v9.voices.w.none"))}</span>}
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

const ICONS = { answer: ["phone", "chat", "list"], followup: ["at", "chat", "clock"] } as const;
export function JobsDemo({ t }: { t: SiteT }) {
  const jobs = (["answer", "followup"] as const).map((key) => ({
    key,
    tab: t(k(`v9.jobs.${key}.tab`)),
    title: t(k(`v9.jobs.${key}.title`)),
    checks: [0, 1, 2].map((i) => t(k(`v9.jobs.${key}.c${i}`))),
    vis: [0, 1, 2].map((i) => ({ icon: ICONS[key][i], small: t(k(`v9.jobs.${key}.v${i}s`)), strong: t(k(`v9.jobs.${key}.v${i}t`)) })),
  }));
  return <JobsClient w={{ tabs: t(k("v9.jobs.w.tabs")), jobs }} />;
}

/** What a late call-back costs, as two plain rows (no metaphor: every word says what happens). */
export function Pipe({ t }: { t: SiteT }) {
  return (
    <div className="cmp" data-part="late-callback">
      <p className="cmp-enq">
        <b>{t(k("v9.cmp.time"))}</b> {t(k("v9.cmp.enq"))}
      </p>
      <div className="cmp-two">
        <div className="cmp-row">
          <small>{t(k("v9.cmp.without"))}</small>
          <p>{t(k("v9.cmp.without.t"))}</p>
        </div>
        <div className="cmp-row is-with">
          <small>{t(k("v9.cmp.with"))}</small>
          <p>{t(k("v9.cmp.with.t"))}</p>
        </div>
      </div>
    </div>
  );
}

export function Faq({ t }: { t: SiteT }) {
  return <FaqClient items={[0, 1, 2, 3, 4, 5].map((i) => ({ q: t(k(`v9.faq.q${i}`)), a: t(k(`v9.faq.a${i}`), planVars()) }))} />;
}

