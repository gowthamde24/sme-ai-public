import "@/design/v9.css";

import { V9Calc, V9Cta, V9Faq, V9Finder, V9Ftr, V9Greet, V9Guard, V9Hdr, V9Hero, V9How, V9Jobs, V9Pricing, V9Try, V9Wit } from "./generated";
import { Reveal, StickyBarLazy } from "./lazy";
import { V9LandingSamples } from "./LandingSamples";
import { landingSamples } from "@/lib/site/landing-samples";
import { V9Chose, V9Dev, V9Picker, V9Why, V9Works } from "./v2";
import type { WaitlistAction } from "@/components/v2/site/WaitlistSection";
import type { SiteLang } from "@/i18n/lang";
import type { SiteT } from "@/i18n/site";
import { shownLangs } from "@/i18n/site-lang";
import { sitePath } from "@/lib/site/paths";

/**
 * The home page of the public site (landing v9, approved by the owner on 23 Nov 2026; the picture is mocks/landing-v9/index.html). Its own header and footer (the other pages keep the site shell's), twelve
 * sections, and the few islands in ./clients. Light only, like the mock; its CSS is design/v9.css, every rule under `.v9`.
 */
export function V9Home({ t, lang, waitlist }: { t: SiteT; lang: SiteLang; /** the early-access action: when the waitlist is on, the section at the foot is the real form (the e-mail line stays as the fallback) */ waitlist?: WaitlistAction }) {
  // The compact "Hear it" section is drawn only when an approved sample is there to play (lib/site/landing-samples.ts: SAMPLE_CALLS=1, public/samples/manifest.json); "Hear a call" scrolls to it, and is not offered without it.
  const hear = landingSamples().length > 0 ? "#sample-calls" : null;
  const hrefs = Object.fromEntries(shownLangs(lang).map((l) => [l, sitePath(l, { kind: "home" })]));
  return (
    <div className="v9">
      <V9Hdr t={t} lang={lang} hrefs={hrefs} />
      <main id="main">
        <V9Hero t={t} lang={lang} hear={hear} />
        <V9Picker t={t} lang={lang} />
        <V9Why t={t} />
        <V9Try t={t} />
        <V9Greet t={t} />
        <V9How t={t} lang={lang} />
        <V9Finder t={t} />
        <V9LandingSamples t={t} lang={lang} />
        {hear ? <V9Chose t={t} /> : null}
        <V9Jobs t={t} />
        <V9Wit t={t} lang={lang} />
        <V9Guard t={t} />
        <V9Calc t={t} />
        <V9Works t={t} />
        <V9Pricing t={t} lang={lang} />
        <V9Dev t={t} lang={lang} />
        <V9Faq t={t} />
        <V9Cta t={t} lang={lang} waitlist={waitlist} />
      </main>
      <V9Ftr t={t} lang={lang} />
      <Reveal />
      <StickyBarLazy hear={hear} join="#early-access" hearLabel={t("v9.v2.hear")} joinLabel={t("v9.hero.5")} />
    </div>
  );
}
