import "@/design/v9.css";

import { V9Faq, V9Finder, V9Ftr, V9Guard, V9Hdr, V9How, V9Jobs, V9Pricing, V9Try, V9Wit } from "./generated";
import { V9Band, V9Biz, V9Hero, V9Late, V9Natural, V9Strip, V9Works } from "./home-sections";
import { EarlySheet } from "./early-sheet";
import { AnimGateLazy, StickyBarLazy } from "./lazy";
import { V9LandingSamples } from "./LandingSamples";
import { hasWaitlist, waitlistWords, type WaitlistAction } from "@/components/v2/site/WaitlistSection";
import type { SiteLang } from "@/i18n/lang";
import type { SiteT } from "@/i18n/site";
import { shownLangs } from "@/i18n/site-lang";
import { turnstileSiteKey } from "@/lib/security/turnstile";
import { landingSamples } from "@/lib/site/landing-samples";
import { SITE_PACKS, textIn } from "@/lib/site/packs";
import { sitePath } from "@/lib/site/paths";
import { WAITLIST_FORM_LANGS, WAITLIST_LANG_NAMES } from "@/lib/waitlist/types";

/**
 * The home page of the public site (redesigned 11 Dec 2026 to the planner's brief, for visitors from an ad): phone first, one button label everywhere, and no input field until the button is pressed. Light only; its CSS
 * is design/v9.css, every rule under `.v9`.
 */
export function V9Home({ t, lang, waitlist, start }: { t: SiteT; lang: SiteLang; /** the early-access action: when the waitlist is on, the button opens the form in a sheet (the contact page and the e-mail line stay as the ways without it) */ waitlist?: WaitlistAction; /** after LAUNCH (14 Dec 2026): the sign-up address; every join button goes there and the waiting-list sheet is not drawn */ start?: string }) {
  // the sample calls are drawn only when the build has approved ones (lib/site/landing-samples.ts: SAMPLE_CALLS=1); the section on how they were made goes with them
  const samples = landingSamples();
  const hrefs = Object.fromEntries(shownLangs(lang).map((l) => [l, sitePath(l, { kind: "home" })]));
  return (
    <div className="v9">
      <V9Hdr t={t} lang={lang} hrefs={hrefs} start={start} />
      <main id="main">
        <V9Hero t={t} lang={lang} start={start} />
        <V9Biz t={t} lang={lang} hear={samples.length > 0} />
        <V9LandingSamples t={t} lang={lang} />
        <V9How t={t} lang={lang} />
        <V9Wit t={t} lang={lang} />
        <V9Try t={t} />
        <V9Jobs t={t} />
        {samples.length > 0 ? <V9Natural t={t} /> : null}
        <V9Works t={t} lang={lang} />
        <V9Finder t={t} />
        <V9Guard t={t} />
        <V9Late t={t} />
        <V9Strip t={t} />
        <V9Pricing t={t} lang={lang} start={start} />
        <V9Faq t={t} />
        <V9Band t={t} lang={lang} start={start} />
      </main>
      <V9Ftr t={t} lang={lang} />
      {hasWaitlist(waitlist) && !start ? (
        <EarlySheet
          title={t("v9.hero.5")}
          close={t("v9.sheet.close")}
          form={{
            lang,
            types: SITE_PACKS.map((p) => ({ slug: p.slug, name: textIn(p.names, lang) })).concat([{ slug: "other", name: t("contact.type.other") }]),
            langs: WAITLIST_FORM_LANGS.map((code) => ({ code, name: WAITLIST_LANG_NAMES[code] })),
            words: waitlistWords(t),
            turnstile: turnstileSiteKey(),
            action: waitlist,
          }}
        />
      ) : null}
      <AnimGateLazy />
      <StickyBarLazy hear={null} join={start ?? "#early-access"} hearLabel={t("v9.v2.hear")} joinLabel={t("v9.hero.5")} />
    </div>
  );
}
