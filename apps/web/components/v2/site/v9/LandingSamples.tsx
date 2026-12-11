import type { SiteLang } from "@/i18n/lang";
import type { SiteT } from "@/i18n/site";
import { landingSamples } from "@/lib/site/landing-samples";
import { LANDING_LANGS, type LandingLang, type LandingSample } from "@/lib/site/landing-samples-types";

import { LandingSamplesLazy } from "./lazy";

/**
 * The home page's compact "Hear it" section (owner, 10 Dec 2026, in the style of a slider of small cards): language pills and ten small cards for the chosen language, nothing taller than two rows of cards. Drawn only
 * when there is an approved sample to play (lib/site/landing-samples.ts; off by default). `samples` is for tests.
 */
export function V9LandingSamples({ t, lang, samples = landingSamples() }: { t: SiteT; lang: SiteLang; samples?: readonly LandingSample[] }) {
  if (samples.length === 0) return null;
  const first: LandingLang = (LANDING_LANGS as readonly string[]).includes(lang) ? (lang as LandingLang) : "en";
  return (
    <section className="sec sec-white" id="sample-calls" aria-labelledby="sample-calls-h">
      <div className="wrap">
        <header className="sec-head">
          <p className="sec-eye">{t("v9.smp.eye")}</p>
          <h2 id="sample-calls-h" className="sec-h2">{t("v9.smp.h")}</h2>
        </header>
        <LandingSamplesLazy samples={samples} first={first} words={{ play: t("v9.lsp.play"), pause: t("v9.lsp.pause"), voice: t("v9.lsp.voice"), tagIn: t("v9.smp.tag.in"), tagOut: t("v9.lsp.tag.out"), langAria: t("v9.smp.lang.aria"), fail: t("v9.lsp.fail"), silent: t("v9.lsp.silent") }} />
        <p className="smp-foot">{t("v9.lsp.foot")}</p>
      </div>
    </section>
  );
}
