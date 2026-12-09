import type { SiteLang } from "@/i18n/lang";
import type { SiteT } from "@/i18n/site";
import { sampleCalls } from "@/lib/site/sample-calls";
import sampleTitles from "@/lib/site/sample-titles.json";
import { SAMPLE_CARD_TITLES, SAMPLE_TYPE_WORDS, type SampleCall, type SampleEntry, type SampleType } from "@/lib/site/sample-calls-types";

import { SampleCallsLazy } from "./lazy";

const TITLES: Readonly<Record<string, Readonly<Record<string, string>>>> = sampleTitles;

/**
 * The card's title in the page's language: the manifest's own where it has one, else the website's translation of its English title (lib/site/sample-titles.json; a title we have not translated stays
 * English). Without a manifest title, the website's title for the sample's kind (an entry with neither was already left out). What is SPOKEN in a sample is never translated: it matches the sound.
 */
function titled(e: SampleEntry, t: SiteT, lang: SiteLang): SampleCall {
  const { card, title, ...rest } = e;
  if (title.en || !card) {
    const ours = title.en ? TITLES[title.en]?.[lang] : undefined;
    return { ...rest, title: (ours && !title[lang] ? { ...title, [lang]: ours } : title) as SampleCall["title"] };
  }
  const ours = t(SAMPLE_CARD_TITLES[card] as Parameters<SiteT>[0]);
  return { ...rest, title: { ...title, en: ours, [lang]: title[lang] ?? ours } };
}

/** The home page's "Sample calls" section: drawn only when there is something to play (lib/site/sample-calls.ts; off by default). `samples` is for tests. */
export function V9SampleCalls({ t, lang, samples: entries = sampleCalls() }: { t: SiteT; lang: SiteLang; samples?: readonly SampleEntry[] }) {
  if (entries.length === 0) return null;
  const samples = entries.map((e) => titled(e, t, lang));
  // the business types the cards name (the label above a card's title)
  const types = (Object.keys(SAMPLE_TYPE_WORDS) as SampleType[]).map((id) => ({ id, label: t(SAMPLE_TYPE_WORDS[id] as Parameters<SiteT>[0]) }));
  return (
    <section className="sec sec-white" id="sample-calls" aria-labelledby="sample-calls-h">
      <div className="wrap">
        <header className="sec-head">
          <p className="sec-eye">{t("v9.smp.eye")}</p>
          <h2 id="sample-calls-h" className="sec-h2">{t("v9.smp.h")}</h2>
          <p className="sec-sub">{t("v9.smp.sub")}</p>
          <p className="smp-fun">{t("v9.smp.fun")}</p>
        </header>
        <SampleCallsLazy
          samples={samples}
          titleLang={lang}
          types={types}
          pageLang={lang}
          layout="grid"
          words={{ groupIn: t("v9.smp.g.in"), groupOut: t("v9.smp.g.out"), groupOutNote: t("v9.smp.g.out.note"), tagIn: t("v9.smp.tag.in"), tagOut: t("v9.smp.tag.out"), langAria: t("v9.smp.lang.aria"), langAll: t("v9.smp.lang.all"), none: t("v9.smp.none"), soonH: t("v9.smp.soon.h"), tagDraft: t("v9.smp.tag.draft"), soonNote: t("v9.smp.soon.note"), prev: t("v9.smp.prev"), next: t("v9.smp.next"), dot: t("v9.smp.dot"), voices: t("v9.smp.voices"), voicesTuned: t("v9.smp.voices.tuned"), play: t("v9.smp.play"), pause: t("v9.smp.pause"), seek: t("v9.smp.seek"), time: t("v9.smp.time"), show: t("v9.smp.show"), hide: t("v9.smp.hide"), label: t("v9.smp.label"), failed: t("v9.smp.failed"), who: { assistant: t("v9.smp.who.assistant"), customer: t("v9.smp.who.customer") } }}
        />
        <p className="smp-foot">{t("v9.smp.foot")}</p>
      </div>
    </section>
  );
}
